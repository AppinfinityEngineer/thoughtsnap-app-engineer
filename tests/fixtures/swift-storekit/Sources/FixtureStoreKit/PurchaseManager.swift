import StoreKit

public actor PurchaseManager {
    public func restorePurchases() async throws {
        try await AppStore.sync()
    }
}
