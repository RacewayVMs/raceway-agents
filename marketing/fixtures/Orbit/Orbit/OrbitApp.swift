import SwiftUI

@main
struct OrbitApp: App {
    @State private var quantity = 2

    var body: some Scene {
        WindowGroup {
            let cart = Cart(unitPriceCents: 350, quantity: quantity)
            VStack(alignment: .leading, spacing: 24) {
                Text("Orbit Coffee").font(.largeTitle.bold())
                Text("House blend · 350¢ each")
                Stepper("Cups: \(quantity)", value: $quantity, in: 1...12)
                Divider()
                Text("Total: \(cart.totalCents)¢")
                    .font(.title.monospacedDigit())
            }
            .padding(24)
        }
    }
}
