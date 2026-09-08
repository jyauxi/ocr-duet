// OCRViewModel.swift
// deepseek-ocr-demo
//
// UI state + the bridge to OCRCore. All mutation happens on the MainActor;
// generation itself runs inside the pipeline's own task off the main thread.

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

    var pdfURL: URL?
    var model: OCRModelKind = .deepseek
    var mode: OCRMode = .gundam
    private(set) var text = ""
    private(set) var phase: Phase = .idle

    /// Loaded packs, one per kind — a switch back does not reload.
    private var pipelines: [OCRModelKind: OCRPipeline] = [:]
    private var task: Task<Void, Never>?

    var isBusy: Bool { phase == .loadingModel || phase == .streaming }

    func open(_ url: URL) {
        cancel()
        pdfURL = url
        text = ""
        phase = .idle
        start()
    }

    /// (Re)start OCR of the current document with the current model + mode.
    func start() {
        guard let pdfURL else { return }
        cancel()
        text = ""
        let model = model
        let mode = mode
        task = Task {
            do {
                let pipeline: OCRPipeline
                if let cached = pipelines[model] {
                    pipeline = cached
                } else {
                    phase = .loadingModel
                    pipeline = try await OCRPipeline.load(model)
                    pipelines[model] = pipeline
                }
                try Task.checkCancellation()
                phase = .streaming
                for try await chunk in pipeline.transcribe(pdfAt: pdfURL, mode: mode) {
                    text += chunk
                }
                phase = .done
            } catch is CancellationError {
                phase = .idle
            } catch {
                phase = .failed(error.localizedDescription)
            }
        }
    }

    func cancel() {
        task?.cancel()
        task = nil
        if isBusy { phase = .idle }
    }
}
