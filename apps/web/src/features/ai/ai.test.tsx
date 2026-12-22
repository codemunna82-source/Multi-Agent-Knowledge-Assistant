import { render, screen } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { vi } from "vitest";
import { AiNote } from "./ai-note";
import { IssueAssist } from "./issue-assist";
import { PostAiTools } from "./post-ai-tools";

vi.mock("./hooks", () => ({ useAiConfig: () => ({ data: { enabled: false, languages: {} } }) }));

const wrap = (ui: React.ReactElement) => render(<QueryClientProvider client={new QueryClient()}>{ui}</QueryClientProvider>);

describe("AI is optional", () => {
  it("renders nothing when AI is off", () => {
    const { container } = wrap(<><IssueAssist text="road broken" onUseCategory={() => {}} onUseTitle={() => {}} onUseTag={() => {}} /><PostAiTools postId="p" body="x" /></>);
    expect(container.textContent).toBe("");
  });
  it("labels AI text as AI", () => {
    render(<AiNote>Written by AI.</AiNote>);
    expect(screen.getByText("AI")).toBeInTheDocument();
    expect(screen.getByText("Written by AI.")).toBeInTheDocument();
  });
});
