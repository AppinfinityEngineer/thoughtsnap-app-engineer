# App Store Copy Template

The App Marketing agent creates the following plain-text files in each app repository under `marketing/`:

```text
marketing/
  app-name-options.txt
  subtitle.txt
  promotional-text.txt
  full-description.txt
  keywords.txt
  review-notes.txt
  release-notes.txt
  screenshot-captions.txt
  privacy-copy.txt
  faq.txt
  website-copy.txt
  launch-copy.txt
```

Each file begins with a short comment header or adjacent metadata record naming the manifest revision, locale, authoring date, target version, approval status, and any applicable character limit. Keep alternative variants clearly separated.

Copy must describe implemented behaviour and verified terms only. It must align with the paywall, IAP products, trial details, privacy declarations, support route, and screenshots. Review notes should give App Review concise access and testing instructions without embedding credentials; share sensitive test access through an approved secret channel.

Publishing, App Store metadata submission, App Review submission, and public launch remain separately gated.
