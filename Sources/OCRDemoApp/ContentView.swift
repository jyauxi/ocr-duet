// ContentView.swift
// deepseek-ocr-demo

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

    /// Verification seam: `swift run OCRDemoApp <path.pdf> [--model deepseek|unlimited]`
    /// routes through the same `open(_:)` the drop handler calls, so screenshot-driven
    /// verification exercises everything downstream of the drop gesture.
    private func openLaunchArgumentIfAny() {
        let arguments = CommandLine.arguments.dropFirst()
        if let index = arguments.firstIndex(of: "--model"),
            arguments.indices.contains(index + 1),
            let kind = OCRModelKind(rawValue: arguments[index + 1])
        {
            viewModel.model = kind
        }
        if let path = arguments.first(where: { $0.lowercased().hasSuffix(".pdf") }) {
            viewModel.open(URL(fileURLWithPath: path))
        }
    }

    // MARK: - Left: PDF drop target + preview

    private var leftPane: some View {
        Group {
            if let url = viewModel.pdfURL {
                PDFKitView(url: url)
            } else {
                VStack(spacing: 12) {
                    Image(systemName: "doc.viewfinder")
                        .font(.system(size: 48))
                        .foregroundStyle(.secondary)
                    Text("Drop a PDF here")
                        .font(.title3)
                        .foregroundStyle(.secondary)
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
        .onDrop(of: [.pdf, .fileURL], isTargeted: $dropTargeted) { providers in
            handleDrop(providers)
        }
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

    // MARK: - Right: streaming text

    private var rightPane: some View {
        ScrollViewReader { proxy in
            ScrollView {
                VStack(alignment: .leading, spacing: 0) {
                    Text(viewModel.text)
                        .font(.system(.body, design: .monospaced))
                        .textSelection(.enabled)
                        .frame(maxWidth: .infinity, alignment: .leading)
                    Color.clear.frame(height: 1).id("tail")
                }
                .padding(12)
            }
            .onChange(of: viewModel.text) {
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
            ProgressView("Loading \(viewModel.model.displayName)…")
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

    // MARK: - Toolbar

    @ToolbarContentBuilder
    private var toolbarContent: some ToolbarContent {
        ToolbarItemGroup {
            Picker("Model", selection: $viewModel.model) {
                ForEach(OCRModelKind.allCases) { kind in
                    Text(kind.displayName).tag(kind)
                }
            }
            .disabled(viewModel.isBusy)

            Picker("Mode", selection: $viewModel.mode) {
                ForEach(OCRMode.allCases) { mode in
                    Text(mode.rawValue).tag(mode)
                }
            }
            .disabled(viewModel.isBusy)

            Button("Run", systemImage: "play.fill") {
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

/// PDFKit preview of the dropped document.
private struct PDFKitView: NSViewRepresentable {
    let url: URL

    func makeNSView(context: Context) -> PDFView {
        let view = PDFView()
        view.autoScales = true
        view.document = PDFDocument(url: url)
        return view
    }

    func updateNSView(_ view: PDFView, context: Context) {
        if view.document?.documentURL != url {
            view.document = PDFDocument(url: url)
        }
    }
}
