import { fireEvent, screen } from "@testing-library/react";

export async function openLungReviewEditor() {
  const alreadyOpen = screen.queryByLabelText<HTMLTextAreaElement>("肺不张的人工解释");
  if (alreadyOpen) return alreadyOpen;
  const trigger = await screen.findByRole("button", { name: "按句对照并编辑肺不张" });
  if (trigger.getAttribute("aria-expanded") !== "true") fireEvent.click(trigger);
  fireEvent.click(screen.getByRole("button", { name: "编辑整项" }));
  return screen.getByLabelText<HTMLTextAreaElement>("肺不张的人工解释");
}
