// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { MemoryRouter, useLocation } from "react-router";
import { afterEach, expect, it, vi } from "vitest";
import { ProfileContext } from "@/contexts/profile-context";
import { en } from "@/i18n/en";
import { api } from "@/lib/api";
import { CronInbox } from "./CronInbox";

vi.mock("@/i18n", () => ({ useI18n: () => ({ t: en }) }));
vi.mock("@/lib/dashboard-flags", () => ({ isDashboardEmbeddedChatEnabled: () => true }));

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});

function Location() {
  const location = useLocation();
  return <output>{location.pathname + location.search}</output>;
}

it("reads the selected profile and continues the session returned by the backend", async () => {
  const list = vi.spyOn(api, "getCronInbox").mockResolvedValue({
    items: [{ session_id: "root", job_id: "j", name: "Weekly", preview: "Evidence", delivered_at: 1200, unread: true }],
    has_more: false,
  });
  const open = vi.spyOn(api, "openCronInboxItem").mockResolvedValue({ session_id: "continued-tip" });
  render(
    <MemoryRouter>
      <ProfileContext.Provider
        value={{
          profile: "research",
          currentProfile: "default",
          profiles: ["default", "research"],
          setProfile: () => {},
        }}
      >
        <CronInbox />
        <Location />
      </ProfileContext.Provider>
    </MemoryRouter>,
  );
  fireEvent.click(await screen.findByRole("button", { name: /Weekly/ }));
  expect(await screen.findByText("/chat?resume=continued-tip")).toBeTruthy();
  expect(list).toHaveBeenCalledWith("research", 0);
  expect(open).toHaveBeenCalledWith("research", "root");
});
