import Link from "next/link";
import { FileQuestionIcon } from "lucide-react";
import { Button } from "@/components/ui/button";

/** notFound() from the case page: unknown or non-numeric id. */
export default function CaseNotFound() {
  return (
    <div className="flex h-full min-h-64 flex-col items-center justify-center gap-3 p-8 text-center">
      <div className="flex size-10 items-center justify-center rounded-full bg-muted text-muted-foreground">
        <FileQuestionIcon className="size-5" />
      </div>
      <h2 className="text-base font-semibold">Кейс олдсонгүй</h2>
      <p className="max-w-sm text-sm text-muted-foreground">Ийм дугаартай хүсэлт байхгүй байна.</p>
      <Button variant="outline" size="sm" asChild>
        <Link href="/cases">Сүүлийн кейс рүү</Link>
      </Button>
    </div>
  );
}
