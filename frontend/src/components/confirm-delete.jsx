import { useState } from "react";
import { errorMessage } from "@/api";
import { ErrorNote } from "@/components/error-note";
import { Button } from "@/components/ui/button";
import {
	Dialog,
	DialogContent,
	DialogDescription,
	DialogFooter,
	DialogHeader,
	DialogTitle,
} from "@/components/ui/dialog";

// Open while `item` is set. `onConfirm` deletes it.
export function ConfirmDelete({ item: current, kind, warning, onConfirm, onClose }) {
	const [busy, setBusy] = useState(false);
	// The last item stays on screen while the dialog fades out
	const [item, setItem] = useState(current);
	if (current && current !== item) setItem(current);
	const [error, setError] = useState("");

	const close = () => {
		setError("");
		onClose();
	};

	const handleDelete = async () => {
		setBusy(true);
		setError("");
		try {
			await onConfirm(item);
			close();
		} catch (err) {
			setError(errorMessage(err, `Could not delete the ${kind}. Try again.`));
		} finally {
			setBusy(false);
		}
	};

	return (
		<Dialog open={!!current} onOpenChange={(open) => !open && close()}>
			<DialogContent className="sm:max-w-sm">
				<DialogHeader>
					<DialogTitle>Delete this {kind}?</DialogTitle>
					<DialogDescription>
						“{item?.title}” {warning} This cannot be undone.
					</DialogDescription>
				</DialogHeader>
				<ErrorNote>{error}</ErrorNote>
				<DialogFooter>
					<Button variant="outline" onClick={close}>
						Keep it
					</Button>
					<Button onClick={handleDelete} disabled={busy}>
						{busy ? "Deleting" : `Delete ${kind}`}
					</Button>
				</DialogFooter>
			</DialogContent>
		</Dialog>
	);
}
