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
});
function setup() {
  const fetchMock = vi.fn(() => new Promise<Response>(() => {}));
  vi.stubGlobal("fetch", fetchMock);
  render(
    <MemoryRouter>
      <Login onLogin={() => {}} />
    </MemoryRouter>,
  );
  const user = screen.getByLabelText("用户名") as HTMLInputElement;
  const password = screen.getByLabelText("密码") as HTMLInputElement;
  return { fetchMock, user, password };
}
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
