import { OnboardingFlow } from "./OnboardingFlow";

test("creates the onboarding flow", () => {
  expect(OnboardingFlow()).toBe("welcome");
});
