import XCTest
@testable import ocrduet

final class OCRDuetCommandTests: XCTestCase {
    func testStatsFileIsRefusedWithAuthorsEval() {
        XCTAssertThrowsError(try OCRDuetCommand.parse(
            ["page.png", "--model", "unlimited", "--authors-eval", "--stats-file", "stats.json"])
        ) { error in
            XCTAssertTrue(OCRDuetCommand.message(for: error).contains("--stats-file"))
        }
    }

    func testStatsFileIsAcceptedForASingleRun() throws {
        _ = try OCRDuetCommand.parse(["page.png", "--model", "unlimited", "--stats-file", "stats.json"])
    }
}
