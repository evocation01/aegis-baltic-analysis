import { describe, it, expect } from "vitest"
import { render, screen } from "@testing-library/react"
import RootLayout from "./layout"

describe("RootLayout", () => {
  it("renders children passed to it", () => {
    render(
      <RootLayout>
        <div data-testid="children">children</div>
      </RootLayout>,
    )
    expect(screen.getByTestId("children")).toBeInTheDocument()
  })
})
