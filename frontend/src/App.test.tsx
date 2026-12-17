import { describe, expect, it } from "vitest";
import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { ThemeProvider } from "@/context/ThemeContext";
import { LandingPage } from "@/pages/LandingPage";

describe("ResolveDesk AI Frontend", () => {
  it("renders landing page branding and key enterprise capabilities", () => {
    render(
      <ThemeProvider>
        <MemoryRouter>
          <LandingPage />
        </MemoryRouter>
      </ThemeProvider>
    );
    expect(screen.getAllByText(/ResolveDesk AI/i).length).toBeGreaterThanOrEqual(1);
    expect(screen.getByText(/9-Agent LangGraph Workflow/i)).toBeTruthy();
    expect(screen.getByText(/Hybrid Qdrant RAG Knowledge Base/i)).toBeTruthy();
  });
});
