import { clsx } from "clsx";
import { twMerge } from "tailwind-merge"

export function cn(...inputs) {
  return twMerge(clsx(inputs));
}

export const timesCited = (count) =>
	`cited ${count.toLocaleString("en")} ${count === 1 ? "time" : "times"}`;

// "A One, B Two, C Three" becomes "A One and 2 others"
export function shortAuthors(author) {
	const names = author.split(", ");
	return names.length > 2
		? `${names[0]} and ${names.length - 1} others`
		: names.join(" and ");
}
