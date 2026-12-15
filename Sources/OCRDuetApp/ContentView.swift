// ContentView.swift
// ocr-duet

import OCRCore
import PDFKit
import SwiftUI
import UniformTypeIdentifiers

struct ContentView: View {
    @State private var viewModel = OCRViewModel()
    @State private var dropTargeted = false

    var body: some View {
        HSplitView {
            leftPane
                .frame(minWidth: 300)
            rightPane
                .frame(minWidth: 300)
        }
        .toolbar { toolbarContent }
        .onAppear { openLaunchArgumentIfAny() }
    }

    /// Verification seam: `swift run OCRDuetApp <path.pdf> [--model deepseek|unlimited]`
    /// routes through the same `open(_:)` the drop handler calls, then auto-starts, so
    /// screenshot-driven verification exercises everything downstream of the gestures.
    private func openLaunchArgumentIfAny() {
        let arguments = CommandLine.arguments.dropFirst()
        if let index = arguments.firstIndex(of: "--model"),
            arguments.indices.contains(index + 1),
            let kind = OCRModelKind(rawValue: arguments[index + 1])
        {
            viewModel.model = kind
        }
        guard let path = arguments.first(where: { $0.lowercased().hasSuffix(".pdf") }) else {
            return
        }
        viewModel.open(URL(fileURLWithPath: path))
        // --auto-pages N walks the DeepSeek per-page flow: display page i, Run,
        // wait, advance — the same start() the button calls, page by page.
        if let index = arguments.firstIndex(of: "--auto-pages"),
            arguments.indices.contains(index + 1),
            let pages = Int(arguments[index + 1])
        {
            Task { @MainActor in
                for i in 0 ..< min(pages, max(viewModel.pageCount, 1)) {
                    viewModel.displayedPageIndex = i
                    viewModel.start()
                    try? await Task.sleep(for: .milliseconds(500))
                    while viewModel.isBusy {
                        try? await Task.sleep(for: .milliseconds(200))
                    }
                }
            }
        } else {
            viewModel.start()
        }
    }

    // MARK: - Left: PDF drop target + single-page preview + page navigation

    private var leftPane: some View {
        VStack(spacing: 0) {
            Group {
                if let url = viewModel.pdfURL {
                    PDFKitView(url: url, pageIndex: viewModel.displayedPageIndex)
                } else {
                    VStack(spacing: 12) {
                        Image(systemName: "doc.viewfinder")
                            .font(.system(size: 48))
                            .foregroundStyle(.secondary)
                        Text("Drop a PDF here")
                            .font(.title3)
                            .foregroundStyle(.secondary)
                        Text(
                            "Two models, two flows: DeepSeek-OCR reads page by page;\nUnlimited-OCR reads the whole document in one fused run."
                        )
                        .font(.callout)
                        .multilineTextAlignment(.center)
                        .foregroundStyle(.tertiary)
                    }
                    .frame(maxWidth: .infinity, maxHeight: .infinity)
                    .background(
                        RoundedRectangle(cornerRadius: 8)
                            .strokeBorder(
                                dropTargeted ? Color.accentColor : Color.secondary.opacity(0.4),
                                style: StrokeStyle(lineWidth: 2, dash: [8]))
                            .padding(16)
                    )
                }
            }
            if viewModel.pageCount > 0 {
                pageBar
            }
        }
        .onDrop(of: [.pdf, .fileURL], isTargeted: $dropTargeted) { providers in
            handleDrop(providers)
        }
    }

    private var pageBar: some View {
        HStack {
            Button(action: { viewModel.displayedPageIndex -= 1 }) {
                Image(systemName: "chevron.left")
            }
            .disabled(viewModel.displayedPageIndex == 0 || viewModel.isBusy)
            Text("Page \(viewModel.displayedPageIndex + 1) of \(viewModel.pageCount)")
                .font(.callout)
                .monospacedDigit()
            Button(action: { viewModel.displayedPageIndex += 1 }) {
                Image(systemName: "chevron.right")
            }
            .disabled(
                viewModel.displayedPageIndex >= viewModel.pageCount - 1 || viewModel.isBusy)
        }
        .padding(8)
    }

    private func handleDrop(_ providers: [NSItemProvider]) -> Bool {
        guard let provider = providers.first else { return false }
        _ = provider.loadObject(ofClass: URL.self) { url, _ in
            guard let url, url.pathExtension.lowercased() == "pdf" else { return }
            Task { @MainActor in
                viewModel.open(url)
            }
        }
        return true
    }

    // MARK: - Right: chat-like blocks of streamed text

    private var rightPane: some View {
        ScrollViewReader { proxy in
            ScrollView {
                VStack(alignment: .leading, spacing: 16) {
                    ForEach(viewModel.blocks) { block in
                        VStack(alignment: .leading, spacing: 6) {
                            Text(block.title)
                                .font(.caption)
                                .fontWeight(.semibold)
                                .foregroundStyle(.secondary)
                                .textCase(.uppercase)
                            Text(block.text)
                                .font(.system(.body, design: .monospaced))
                                .textSelection(.enabled)
                                .frame(maxWidth: .infinity, alignment: .leading)
                                .padding(10)
                                .background(
                                    RoundedRectangle(cornerRadius: 8)
                                        .fill(Color.secondary.opacity(0.08)))
                        }
                    }
                    Color.clear.frame(height: 1).id("tail")
                }
                .padding(12)
            }
            .onChange(of: viewModel.blocks) {
                if viewModel.phase == .streaming {
                    proxy.scrollTo("tail", anchor: .bottom)
                }
            }
            .overlay(alignment: .center) { statusOverlay }
        }
    }

    @ViewBuilder
    private var statusOverlay: some View {
        switch viewModel.phase {
        case .loadingModel:
            loadingOverlay
                .padding()
                .background(.regularMaterial, in: RoundedRectangle(cornerRadius: 8))
        case .failed(let message):
            Label(message, systemImage: "exclamationmark.triangle")
                .foregroundStyle(.red)
                .padding()
                .background(.regularMaterial, in: RoundedRectangle(cornerRadius: 8))
        case .idle, .streaming, .done:
            EmptyView()
        }
    }

    /// A first-run download is gigabytes and can run for an hour on a slow link
    /// (README, "How long the first run takes"), so it gets a determinate bar, the
    /// size pulled so far, and the reminder that Cancel works.
    @ViewBuilder
    private var loadingOverlay: some View {
        let status = viewModel.loadStatus
        VStack(spacing: 8) {
            if let fraction = status?.fraction {
                ProgressView(value: fraction) {
                    Text(status?.title ?? "Downloading…")
                } currentValueLabel: {
                    Text(status?.detail ?? "")
                        .monospacedDigit()
                        .foregroundStyle(.secondary)
                }
                .frame(width: 320)
                Text("First run only — the model is cached for next time. Cancel stops it.")
                    .font(.caption)
                    .foregroundStyle(.secondary)
            } else {
                ProgressView(status?.title ?? "Loading \(viewModel.model.displayName)…")
            }
        }
    }

    // MARK: - Toolbar

    @ToolbarContentBuilder
    private var toolbarContent: some ToolbarContent {
        ToolbarItemGroup {
            Picker("Model", selection: $viewModel.model) {
                ForEach(OCRModelKind.demoModels) { kind in
                    Text(kind.displayName).tag(kind)
                }
            }
            .disabled(viewModel.isBusy)

            // Fused runs are base-mode by definition (Python infer_multi);
            // the crop-mode choice only applies to DeepSeek's per-page flow.
            Picker("Mode", selection: $viewModel.mode) {
                ForEach(OCRMode.allCases) { mode in
                    Text(mode.rawValue).tag(mode)
                }
            }
            .disabled(viewModel.isBusy || viewModel.model == .unlimited)

            Button(
                viewModel.model == .deepseek
                    ? "OCR Page \(viewModel.displayedPageIndex + 1)"
                    : "Start Fused",
                systemImage: "play.fill"
            ) {
                viewModel.start()
            }
            .disabled(viewModel.pdfURL == nil || viewModel.isBusy)

            Button("Cancel", systemImage: "stop.fill") {
                viewModel.cancel()
            }
            .disabled(!viewModel.isBusy)
        }
    }
}

/// PDFKit preview pinned to one page; the page follows `pageIndex`.
private struct PDFKitView: NSViewRepresentable {
    let url: URL
    let pageIndex: Int

    func makeNSView(context: Context) -> PDFView {
        let view = PDFView()
        view.autoScales = true
        view.displayMode = .singlePage
        view.document = PDFDocument(url: url)
        return view
    }

    func updateNSView(_ view: PDFView, context: Context) {
        if view.document?.documentURL != url {
            view.document = PDFDocument(url: url)
        }
        if let page = view.document?.page(at: pageIndex),
            view.currentPage != page
        {
            view.go(to: page)
        }
    }
}
