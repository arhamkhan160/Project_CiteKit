import { useEffect } from "react";

// The browser tab's title. index.html holds the landing page's.
const HOME = document.title;

export function useTitle(title) {
	useEffect(() => {
		document.title = title ? `${title} | CiteKit` : HOME;
	}, [title]);
}
