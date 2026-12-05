import { useState } from "react";
import { authErrorMessage } from "@/auth/messages";
import { startGoogleSignIn } from "@/auth/google";
import { Button } from "./Button";

export function GoogleButton({ label = "Continue with Google", onError }: { label?: string; onError: (message: string | null) => void }) {
  const [busy, setBusy] = useState(false);
  return (
    <Button
      block
      size="lg"
      loading={busy}
      onClick={async () => {
        onError(null);
        setBusy(true);
        try {
          await startGoogleSignIn(); // navigates away on success
        } catch (error) {
          onError(authErrorMessage(error));
          setBusy(false);
        }
      }}
    >
      {label}
    </Button>
  );
}
