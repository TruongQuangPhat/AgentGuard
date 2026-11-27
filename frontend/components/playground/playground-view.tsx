"use client";

import { useRouter } from "next/navigation";

import { CreatedPage, PageGone } from "@/components/playground/created-page";
import { PlaygroundForm } from "@/components/playground/playground-form";
import { UUID_PATTERN } from "@/lib/evidence";
import {
  defaultPlaygroundApi,
  defaultStartRunApi,
  type PlaygroundApi,
  type StartRunApi,
} from "@/lib/lab-api";

/**
 * `/playground` shows the form; `/playground?page=<uuid>` shows that page and the run box, so a
 * reload keeps the page just created (D150). Any other `page` value is treated as not found.
 */
export function PlaygroundView({
  pageId,
  playgroundApi = defaultPlaygroundApi,
  startApi = defaultStartRunApi,
}: {
  pageId?: string;
  playgroundApi?: PlaygroundApi;
  startApi?: StartRunApi;
}) {
  const router = useRouter();

  if (pageId === undefined) {
    return (
      <PlaygroundForm
        api={playgroundApi}
        onCreated={(created) => router.push(`/playground?page=${created.product_id}`)}
      />
    );
  }
  if (!UUID_PATTERN.test(pageId)) return <PageGone />;
  return <CreatedPage productId={pageId} playgroundApi={playgroundApi} startApi={startApi} />;
}
