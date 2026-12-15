// OCRViewModel.swift
// ocr-duet
//
// UI state + the bridge to OCRCore. All mutation happens on the MainActor;
// generation itself runs inside the pipeline's own task off the main thread.
//
// Two deliberately different flows (the demo's point):
// - DeepSeek: user-paced. Navigate to a page, press Run, that page streams into
//   its own chat block — one session per page, the model's actual contract.
// - Unlimited: one fused job. Every page goes into a single generation; the
//   stream emits OCRPipeline.pageMarker between pages, and the left pane
//   follows along by splitting blocks at each marker.

import Foundation
import Observation
import OCRCore

@Observable
@MainActor
final class OCRViewModel {
    enum Phase: Equatable {
        case idle
        case loadingModel
        case streaming
        case done
        case failed(String)
    }

    /// One chat-like block in the right pane.
    struct Block: Identifiable, Equatable {
        let id = UUID()
        var title: String
        var text = ""
    }

    var pdfURL: URL?
    var model: OCRModelKind = .deepseek
    var mode: OCRMode = .gundam
    /// 0-based page shown in the left pane (user-driven for DeepSeek,
    /// stream-driven during a fused run).
    var displayedPageIndex = 0
    private(set) var pageCount = 0
    private(set) var blocks: [Block] = []
    private(set) var phase: Phase = .idle

    /// What a model load is doing right now: the pack it found, or the Hub
    /// download it started. A first run fetches several GB, so this drives real
    /// feedback rather than an unexplained spinner.
    struct LoadStatus: Equatable {
        var title: String
        /// Byte detail, once the download reports any ("1.2 GB of 3.2 GB").
        var detail: String?
        /// 0…1 while downloading; nil means indeterminate.
        var fraction: Double?
    }

    private(set) var loadStatus: LoadStatus?

    /// Loaded packs, one per kind — a switch back does not reload.
    private var pipelines: [OCRModelKind: OCRPipeline] = [:]
    private var task: Task<Void, Never>?

    var isBusy: Bool { phase == .loadingModel || phase == .streaming }

    func open(_ url: URL) {
        cancel()
        pdfURL = url
        pageCount = OCRPipeline.pageCount(of: url)
        displayedPageIndex = 0
        blocks = []
        phase = .idle
    }

    /// Run button: DeepSeek OCRs the displayed page; Unlimited starts the fused job.
    func start() {
        switch model {
        case .deepseek, .deepseek2: startPage()
        case .unlimited, .unlimited2: startFused()
        }
    }

    /// OCR the currently displayed page in a fresh session (DeepSeek flow).
    private func startPage() {
        guard let pdfURL else { return }
        cancel()
        let pageIndex = displayedPageIndex
        let mode = mode
        blocks.append(Block(title: "Page \(pageIndex + 1) — \(model.displayName) (\(mode.rawValue))"))
        task = Task {
            do {
                let pipeline = try await loadedPipeline(.deepseek)
                try Task.checkCancellation()
                phase = .streaming
                for try await chunk in pipeline.transcribe(pdfAt: pdfURL, pageIndex: pageIndex, mode: mode) {
                    blocks[blocks.count - 1].text += chunk
                }
                phase = .done
            } catch is CancellationError {
                phase = .idle
            } catch {
                phase = .failed(error.localizedDescription)
            }
        }
    }

    /// One generation over the whole document (Unlimited flow). Splits blocks
    /// and advances the left pane at each page marker. The marker can straddle
    /// stream chunks, so the accumulated block text is scanned, not the chunk.
    private func startFused() {
        guard let pdfURL else { return }
        cancel()
        blocks = []
        displayedPageIndex = 0
        blocks.append(Block(title: "Page 1 — \(OCRModelKind.unlimited.displayName) (fused)"))
        task = Task {
            do {
                let pipeline = try await loadedPipeline(.unlimited)
                try Task.checkCancellation()
                phase = .streaming
                for try await chunk in pipeline.transcribeFused(pdfAt: pdfURL) {
                    blocks[blocks.count - 1].text += chunk
                    splitAtPageMarkers()
                }
                phase = .done
            } catch is CancellationError {
                phase = .idle
            } catch {
                phase = .failed(error.localizedDescription)
            }
        }
    }

    private func splitAtPageMarkers() {
        while let range = blocks[blocks.count - 1].text.range(of: OCRPipeline.pageMarker) {
            let tail = String(blocks[blocks.count - 1].text[range.upperBound...])
            blocks[blocks.count - 1].text = String(blocks[blocks.count - 1].text[..<range.lowerBound])
            displayedPageIndex = min(displayedPageIndex + 1, max(pageCount - 1, 0))
            blocks.append(
                Block(
                    title: "Page \(displayedPageIndex + 1) — \(OCRModelKind.unlimited.displayName) (fused)",
                    text: tail))
        }
    }

    private func loadedPipeline(_ kind: OCRModelKind) async throws -> OCRPipeline {
        if let cached = pipelines[kind] { return cached }
        phase = .loadingModel
        loadStatus = LoadStatus(title: "Loading \(kind.displayName)…")
        let pipeline = try await OCRPipeline.load(kind) { [weak self] event in
            Task { @MainActor in self?.report(event, for: kind) }
        }
        pipelines[kind] = pipeline
        loadStatus = nil
        return pipeline
    }

    /// A first run with no local pack downloads several GB — say so, and keep
    /// saying it, rather than leaving a bare spinner up for minutes.
    private func report(_ event: OCRLoadEvent, for kind: OCRModelKind) {
        switch event {
        case .usingLocalPack, .usingCachedSnapshot:
            loadStatus = LoadStatus(title: "Loading \(kind.displayName)…")

        case .downloading(let id, let size, _):
            loadStatus = LoadStatus(
                title: "Downloading \(id)", detail: "about \(size)", fraction: 0)

        case .downloadProgress(let fraction, let total):
            // Real progress overrides whatever was announced. The cached-snapshot
            // check is looser than the downloader's own, so a partial cache can be
            // announced as cached and then fetched — show the fetch when it happens.
            guard total > 0, fraction < 1 else { return }
            loadStatus = LoadStatus(
                title: "Downloading \(kind.hubID)",
                detail: total > 0
                    ? "\(Self.gigabytes(Int64(fraction * Double(total)))) of "
                        + "\(Self.gigabytes(total))"
                    : "about \(kind.approximateDownloadSize)",
                fraction: fraction)
        }
    }

    private static func gigabytes(_ bytes: Int64) -> String {
        String(format: "%.2f GB", Double(bytes) / 1_000_000_000)
    }

    func cancel() {
        task?.cancel()
        task = nil
        if isBusy { phase = .idle }
    }
}
