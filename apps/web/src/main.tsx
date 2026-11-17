import { createRoot } from "react-dom/client";
import { createBrowserRouter, RouterProvider } from "react-router";
import { App } from "./App";
import "./style.css";
const root = document.getElementById("root");
if (!root) throw new Error("Missing root");
const router = createBrowserRouter([{ path: "*", element: <App historyBlocking /> }]);
createRoot(root).render(<RouterProvider router={router} />);
