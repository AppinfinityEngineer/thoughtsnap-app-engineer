import * as IAP from "react-native-iap";

export class IAPService {
  async restorePurchases() {
    return IAP.getAvailablePurchases();
  }
}
