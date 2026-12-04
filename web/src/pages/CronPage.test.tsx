// @vitest-environment jsdom
import { act, cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { afterEach, expect, it, vi } from "vitest";
import { api, type CronJob } from "@/lib/api";
import { en } from "@/i18n/en";
import CronPage from "./CronPage";

vi.mock("@/i18n", () => ({ useI18n: () => ({ t: en, locale: "en" }) }));
vi.mock("@/contexts/usePageHeader", () => {
  const setEnd = () => {};
  return { usePageHeader: () => ({ setEnd }) };
});

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});

it("stops the visible profile's exact run while its Run now request is pending", async () => {
  const job: CronJob = { id: "weekly", name: "Weekly report", profile: "research", enabled: true };
  const live = { ...job, live_execution: { id: "attempt-1", status: "running" } };
  vi.spyOn(api, "getProfiles").mockResolvedValue({ profiles: [] });
  vi.spyOn(api, "getCronDeliveryTargets").mockResolvedValue({ targets: [] });
  vi.spyOn(api, "getSkills").mockResolvedValue([]);
  vi.spyOn(api, "getToolsets").mockResolvedValue([]);
  vi.spyOn(api, "getModelOptions").mockRejectedValue(new Error("no providers configured"));
  vi.spyOn(api, "getCronJobs").mockResolvedValueOnce([job]).mockResolvedValue([live]);
  let finish!: (job: CronJob) => void;
  vi.spyOn(api, "triggerCronJob").mockReturnValue(new Promise((resolve) => { finish = resolve; }));
  const cancel = vi.spyOn(api, "cancelCronJob").mockResolvedValue({ cancelled: true, execution_id: "attempt-1" });

  render(<MemoryRouter><CronPage /></MemoryRouter>);
  fireEvent.click(await screen.findByRole("button", { name: en.cron.triggerNow }));
  const stop = await screen.findByRole<HTMLButtonElement>("button", { name: en.cron.control!.stop });
  expect(stop.disabled).toBe(true);
  await waitFor(() => expect(stop.disabled).toBe(false), { timeout: 5000 });
  fireEvent.click(stop);
  expect(cancel).toHaveBeenCalledWith("weekly", "research", "attempt-1");
  await act(async () => finish({ ...job, last_status: "cancelled" }));
  expect(await screen.findByText(en.cron.control!.stopped)).toBeTruthy();
});
