# Mobile Standards

## Stack and structure

Use React Native with Expo and strict TypeScript. Prefer Expo-supported modules and development builds before introducing custom native code. Keep features vertically organised with typed domain, data, and presentation boundaries. Centralise runtime configuration and validate it at startup.

## State and data

- Design local-first where suitable: reads should remain useful offline, writes should queue or fail clearly, and sync status must be visible when it affects user trust.
- Choose CloudKit/iCloud sync only after documenting platform scope, account requirements, conflict policy, deletion behaviour, and recovery behaviour.
- Never place secrets in the app bundle. Treat all client input and entitlements as untrusted at server boundaries.

## UX states

Every relevant screen must define loading, empty, error, offline, permission-denied, and recovery states. Onboarding and paywall flows must support interruption and restoration. Use accessible labels, logical focus order, scalable text, sufficient contrast, reduced-motion preferences, and usable touch targets.

## Monetisation

- Hard paywalls are the default commercial posture; the manifest defines where entitlement is required.
- Digital features and subscriptions must use App Store-compliant in-app purchases.
- Provide restore purchases, accurate pricing and trial disclosure, entitlement refresh, billing recovery, and privacy/terms links.
- Do not imply guaranteed outcomes or obscure recurring charges. Keep purchase SDKs behind an entitlement interface and verify important entitlement state appropriately.

## Build and updates

- Use EAS Build and EAS Submit with separate development, preview, and production profiles.
- Normal commits must never automatically start EAS Build.
- TestFlight builds are triggered deliberately through a manual GitHub Actions dispatch or an explicitly authorised local command.
- Use Expo Updates only for changes allowed by App Store policy and compatible with the installed native runtime. Define runtime versions and rollback procedures.
- Native dependency, permission, entitlement, or privacy-manifest changes require a new binary.

## Testing

Cover domain logic, critical components, navigation, persistence, purchases, entitlement restoration, offline recovery, and analytics contracts. Run critical end-to-end flows on representative devices before TestFlight, including fresh install, upgrade, purchase sandbox, restore, and accessibility checks.
