import XCTest

final class CartTests: XCTestCase {
    func testTotal() {
        let cart = Cart(unitPriceCents: 350, quantity: 2)
        XCTAssertEqual(cart.totalCents, 700)
    }
}
