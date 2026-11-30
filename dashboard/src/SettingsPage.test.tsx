import {
  cleanup,
  fireEvent,
  render,
  screen,
  within,
} from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import type { Handler } from "./api";
import { rememberedAppearance, showAppearance } from "./appearance";
import { DANA, MARCUS } from "./auth-stand-in";
import { MeContext } from "./me";
import { STARTING_WIRE } from "./settings-stand-in";
import { SettingsPage } from "./SettingsPage";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  window.localStorage.clear();
  delete document.documentElement.dataset.theme;
});

const models = [
  {
    model: "openai/gpt-6-luna",
    efforts: ["none", "low", "medium"],
    input_price: "0.1",
    output_price: "0.5",
  },
];

interface Change {
  settings: typeof STARTING_WIRE;
  changed_by: string | null;
  changed_at: string;
}

const first: Change = {
  settings: STARTING_WIRE,
  changed_by: null,
  changed_at: "2026-11-30T09:00:00Z",
};

/** A backend that keeps what it is sent, or refuses it. */
function backend(refusal?: string) {
  const history = [first];
  return vi.fn((_url: string, init?: RequestInit) => {
    if (init?.method === "PUT") {
      if (refusal)
        return Promise.resolve(
          Response.json({ detail: refusal }, { status: 403 }),
        );
      history.unshift({
        settings: JSON.parse(init.body as string) as typeof STARTING_WIRE,
        changed_by: "Dana Whitfield",
        changed_at: "2026-11-30T10:00:00Z",
      });
    }
    const settings = history[0]?.settings;
    return Promise.resolve(Response.json({ settings, history, models }));
  });
}

async function show(fetchMock: ReturnType<typeof vi.fn>, me: Handler = DANA) {
  vi.stubGlobal("fetch", fetchMock);
  render(
    <MeContext value={me}>
      <SettingsPage />
    </MeContext>,
  );
  await screen.findByRole("form", { name: "Settings" });
}

function type(label: string, value: string) {
  fireEvent.change(screen.getByLabelText(label), { target: { value } });
}

const input = (label: string) => screen.getByLabelText<HTMLInputElement>(label);

it("shows every setting, the models allowed and who changed what", async () => {
  await show(backend());
  expect(input("Approval limit").value).toBe("1000.00");
  expect(input("Accuracy floor").value).toBe("60");
  expect(input("Cost per claim, tolerance").value).toBe("100");
  expect(input("Spending limit for each round").value).toBe("0.50");
  const allowed = screen.getByRole("table", { name: "Models allowed" });
  expect(within(allowed).getByText("none, low, medium")).toBeDefined();
  expect(within(allowed).getByText("$0.500")).toBeDefined();
  expect(screen.getByText("The starting settings")).toBeDefined();
  expect(screen.getByText("Setup")).toBeDefined();
});

it("asks before it saves, and records the change", async () => {
  const fetchMock = backend();
  await show(fetchMock);
  const save = () =>
    screen.getByRole<HTMLButtonElement>("button", { name: "Save settings" });
  expect(save().disabled).toBe(true);

  type("Approval limit", "500");
  fireEvent.click(save());
  const dialog = screen.getByRole("dialog", { name: "Save these settings?" });
  expect(
    within(dialog).getByText("Approval limit: $1,000.00 to $500.00"),
  ).toBeDefined();
  expect(fetchMock).toHaveBeenCalledTimes(1);

  fireEvent.click(within(dialog).getByRole("button", { name: "Save" }));
  expect(await screen.findByText("Dana Whitfield")).toBeDefined();
  expect(screen.queryByRole("dialog")).toBeNull();
  const put = fetchMock.mock.calls.find(([, init]) => init?.method === "PUT");
  expect(JSON.parse(put?.[1]?.body as string)).toEqual({
    ...STARTING_WIRE,
    approval_limit: "500.00",
  });
  expect(input("Approval limit").value).toBe("500.00");
});

it("saves nothing when the dialog is canceled, by button or by Escape", async () => {
  const fetchMock = backend();
  await show(fetchMock);
  type("Claim agents at once in a round's evaluations", "10");
  fireEvent.click(screen.getByRole("button", { name: "Save settings" }));
  fireEvent.click(screen.getByRole("button", { name: "Cancel" }));
  expect(screen.queryByRole("dialog")).toBeNull();
  fireEvent.click(screen.getByRole("button", { name: "Save settings" }));
  fireEvent(screen.getByRole("dialog"), new Event("cancel"));
  expect(screen.queryByRole("dialog")).toBeNull();
  expect(fetchMock).toHaveBeenCalledTimes(1);
});

it("keeps the dialog open with the reason when a save is refused", async () => {
  await show(backend("Marcus Oyelaran can't change the settings"));
  type("Judge's grade floor", "1.5");
  fireEvent.click(screen.getByRole("button", { name: "Save settings" }));
  fireEvent.click(screen.getByRole("button", { name: "Save" }));
  const dialog = screen.getByRole("dialog");
  expect(
    await within(dialog).findByText(
      "Marcus Oyelaran can't change the settings",
    ),
  ).toBeDefined();
});

it("says what to type instead of a value outside its range", async () => {
  await show(backend());
  const save = screen.getByRole<HTMLButtonElement>("button", {
    name: "Save settings",
  });
  type("Approval limit", "500,50");
  expect(
    screen.getByText(
      "Enter an amount such as 500 or 0.50, from 0 to 1,000,000.",
    ),
  ).toBeDefined();
  expect(input("Approval limit").getAttribute("aria-invalid")).toBe("true");
  expect(save.disabled).toBe(true);
  type("Approval limit", "500.50");
  expect(save.disabled).toBe(false);
  type("Claim agents at once in a round's evaluations", "26");
  expect(screen.getByText("Enter from 1 to 25.")).toBeDefined();
  expect(save.disabled).toBe(true);
});

it("tells a handler who may not change the settings why", async () => {
  await show(backend(), MARCUS);
  expect(input("Approval limit").disabled).toBe(true);
  expect(
    screen.getByText(/You can't change the settings: .* Ask one of them/),
  ).toBeDefined();
  expect(screen.queryByRole("button", { name: "Save settings" })).toBeNull();
});

it("changes the appearance at once and remembers it", async () => {
  await show(backend(), MARCUS);
  const choose = (name: string) => {
    fireEvent.click(screen.getByRole("radio", { name }));
  };
  choose("Dark");
  expect(document.documentElement.dataset.theme).toBe("dark");
  expect(rememberedAppearance()).toBe("dark");
  delete document.documentElement.dataset.theme;
  showAppearance();
  expect(document.documentElement.dataset.theme).toBe("dark");
  choose("Light");
  expect(document.documentElement.dataset.theme).toBe("light");
  choose("Same as the computer");
  expect(document.documentElement.dataset.theme).toBeUndefined();
  expect(rememberedAppearance()).toBe("system");
});

it("says so when the settings cannot be loaded, and still sets the look", async () => {
  vi.stubGlobal(
    "fetch",
    vi.fn(() => Promise.resolve(new Response("", { status: 500 }))),
  );
  render(<SettingsPage />);
  expect(
    await screen.findByText("The settings could not be loaded."),
  ).toBeDefined();
  expect(screen.getByRole("radio", { name: "Dark" })).toBeDefined();
});
