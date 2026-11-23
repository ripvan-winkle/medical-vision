// @vitest-environment jsdom
import { afterEach, expect, it, vi } from "vitest";
import {
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
} from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { Login } from "./pages";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  vi.unstubAllEnvs();
});
function setup(resumingSession = false) {
  const fetchMock = vi.fn(() => new Promise<Response>(() => {}));
  vi.stubGlobal("fetch", fetchMock);
  render(
    <MemoryRouter>
      <Login onLogin={() => {}} resumingSession={resumingSession} />
    </MemoryRouter>,
  );
  const user = screen.getByLabelText("用户名") as HTMLInputElement;
  const password = screen.getByLabelText("密码") as HTMLInputElement;
  return { fetchMock, user, password };
}
it("starts empty without requesting a login recommendation and supports password managers", () => {
  const { fetchMock, user, password } = setup();
  expect(user.value).toBe("");
  expect(password.value).toBe("");
  expect([user.name, user.autocomplete]).toEqual(["username", "username"]);
  expect([password.name, password.autocomplete]).toEqual(["password", "current-password"]);
  expect(fetchMock).not.toHaveBeenCalled();
});
it("submits the configured local development credentials in one click", () => {
  vi.stubGlobal("location", { origin: "http://127.0.0.1:15173" });
  vi.stubEnv("DEV", true);
  vi.stubEnv("VITE_LOCAL_LOGIN_USERNAME", "local-test-user");
  vi.stubEnv("VITE_LOCAL_LOGIN_PASSWORD", "fixture-password");
  const { fetchMock, user, password } = setup();
  expect(user.value).toBe("local-test-user");
  expect(password.value).toBe("fixture-password");
  expect(fetchMock).not.toHaveBeenCalled();
  fireEvent.click(screen.getByRole("button", { name: "进入影像工作台" }));
  expect(fetchMock).toHaveBeenCalledWith("/api/auth/login", expect.objectContaining({
    body: JSON.stringify({ username: "local-test-user", password: "fixture-password" }),
  }));
});
it.each([
  { dev: false, origin: "http://127.0.0.1:15173", resuming: false },
  { dev: true, origin: "https://vision.example.invalid", resuming: false },
  { dev: true, origin: "http://127.0.0.1:15173", resuming: true },
])("keeps defaults out of other login contexts (%o)", ({ dev, origin, resuming }) => {
  vi.stubGlobal("location", { origin });
  vi.stubEnv("DEV", dev);
  vi.stubEnv("VITE_LOCAL_LOGIN_USERNAME", "local-test-user");
  vi.stubEnv("VITE_LOCAL_LOGIN_PASSWORD", "fixture-password");
  const { fetchMock, user, password } = setup(resuming);
  expect(user.value).toBe("");
  expect(password.value).toBe("");
  expect(fetchMock).not.toHaveBeenCalled();
});
it("submits browser-filled values present on the form", () => {
  const { fetchMock, user, password } = setup();
  user.value = "password-manager-test";
  password.value = "browser-filled-password";
  fireEvent.click(screen.getByRole("button", { name: "进入影像工作台" }));
  expect(fetchMock).toHaveBeenCalledWith("/api/auth/login", expect.objectContaining({
    body: JSON.stringify({ username: "password-manager-test", password: "browser-filled-password" }),
  }));
});
it("Enter on valid password submits once and ignores repeat while pending", async () => {
  const { fetchMock, user, password } = setup();
  fireEvent.change(user, { target: { value: "testadmin" } });
  fireEvent.change(password, { target: { value: "password" } });
  fireEvent.keyDown(password, { key: "Enter", code: "Enter" });
  await waitFor(() => expect(fetchMock).toHaveBeenCalledTimes(1));
  fireEvent.keyDown(password, { key: "Enter", code: "Enter", repeat: true });
  fireEvent.keyDown(password, { key: "Enter", code: "Enter" });
  expect(fetchMock).toHaveBeenCalledTimes(1);
});
it("Enter preserves native required-field validation and IME composition", () => {
  const { fetchMock, user, password } = setup();
  fireEvent.change(password, { target: { value: "password" } });
  const invalid = vi.fn();
  user.addEventListener("invalid", invalid);
  fireEvent.keyDown(password, { key: "Enter", code: "Enter" });
  expect(invalid).toHaveBeenCalledTimes(1);
  expect(fetchMock).not.toHaveBeenCalled();
  fireEvent.change(user, { target: { value: "testadmin" } });
  fireEvent.keyDown(password, {
    key: "Enter",
    code: "Enter",
    isComposing: true,
    keyCode: 229,
  });
  expect(fetchMock).not.toHaveBeenCalled();
});
