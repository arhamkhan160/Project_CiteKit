import { Component } from "react";
import { Button } from "@/components/ui/button";

// Shown instead of a blank page when a page crashes or its code fails to load
export class ErrorBoundary extends Component {
	state = { failed: false };

	static getDerivedStateFromError() {
		return { failed: true };
	}

	render() {
		if (!this.state.failed) return this.props.children;
		return (
			<main className="flex min-h-svh flex-col items-center justify-center gap-4 px-4 text-center">
				<h1 className="text-xl font-bold">This page stopped working</h1>
				<p className="text-sm text-muted-foreground">
					Your projects and saved papers are safe. Reload to continue.
				</p>
				<Button onClick={() => window.location.reload()}>Reload the page</Button>
			</main>
		);
	}
}
