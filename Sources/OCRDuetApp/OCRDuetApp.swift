// OCRDuetApp.swift
// ocr-duet
//
// Two-pane macOS demo for TWO models — DeepSeek-OCR (user-paced, page by
// page) and Unlimited-OCR (fused whole-document runs): PDF on the left,
// streamed OCR text on the right.
// SwiftPM executable — the activation dance makes the window front when
// launched via `swift run` (no app bundle).

import AppKit
import SwiftUI

@main
struct OCRDuetApp: App {
    @NSApplicationDelegateAdaptor(AppDelegate.self) private var appDelegate

    var body: some Scene {
        WindowGroup("OCR Duet — DeepSeek-OCR & Unlimited-OCR") {
            ContentView()
                .frame(minWidth: 900, minHeight: 600)
        }
    }
}

final class AppDelegate: NSObject, NSApplicationDelegate {
    func applicationDidFinishLaunching(_ notification: Notification) {
        NSApplication.shared.setActivationPolicy(.regular)
        NSApplication.shared.activate(ignoringOtherApps: true)
    }
}
