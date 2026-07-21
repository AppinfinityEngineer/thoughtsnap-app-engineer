# Product Specification: Porchlight Checklist

## Summary

A lightweight personal checklist that helps people remember small departure and arrival routines without creating an account.

## Target user

People who want a calm, repeatable way to remember everyday home routines.

## Problem and value

Small but important routine steps are easy to forget when leaving or returning home.

Create private reusable routines that remain fast and dependable without a network connection.

## Target platform

ios

## Core journey

1. Create a named routine from a short checklist.
2. Start the routine before leaving or after arriving home.
3. Mark each item complete and see the routine reset for next time.
4. Optionally enable iCloud sync after reviewing its privacy and conflict behaviour.

## V1 features

- Create, edit, reorder, archive, and run reusable checklists.
- Store all routine content locally and work fully offline.
- Offer optional iCloud sync, subject to product and privacy approval.
- Record anonymous, opt-out analytics for onboarding completion and routine completion only.
- Evaluate a one-time purchase or subscription that unlocks unlimited routines; do not assume a model or price.

## Commercial model

unknown

## Data and privacy

Routine names and checklist items are private user-authored data. Store them on-device, collect no account identity, exclude content from analytics, provide deletion, and disclose optional iCloud sync before it is enabled.

## Service requirements

- Backend: not-required
- Authentication: not-required
- AI: not-required

## Release goal

An internal TestFlight candidate that demonstrates the complete local-first routine journey, offline recovery, accessibility, optional sync decision boundary, and sandbox-ready purchase boundary without triggering a build.

## Explicit exclusions

- Shared household collaboration.
- Location tracking or reminders based on location.
- A web app or Android release in v1.
- A custom backend, Render service, MongoDB Atlas, or account system.
- AI-generated routines.
- Production provisioning, App Review submission, or public release.
