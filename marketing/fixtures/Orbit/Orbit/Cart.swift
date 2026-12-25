struct Cart {
    let unitPriceCents: Int
    let quantity: Int

    var totalCents: Int {
        unitPriceCents + quantity
    }
}
