import { LabView } from "@/components/lab/lab-view";
import { PageHeader } from "@/components/page-header";

export default function LabPage() {
  return (
    <main className="mx-auto flex w-full max-w-3xl flex-1 flex-col gap-6 px-4 py-6 sm:py-10">
      <PageHeader
        title="Phòng thử nghiệm"
        description="Sáu tình huống mua hàng có sẵn. Chạy mỗi tình huống khi tắt rồi khi bật AgentGuard để so sánh."
      />
      <LabView />
    </main>
  );
}
