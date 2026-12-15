import { http } from "@/utils/http";
import { ref, watch, type Ref } from "vue";

export const resetLabels: Record<string, string> = {
  continuous: "全校永久连续",
  year: "全校每年",
  department: "每部门每年",
  event: "每项赛事每年",
  session: "每项赛事每届",
  batch: "每个批次",
  award: "每项赛事每年按奖项"
};
export const fileLabels: Record<string, string> = {
  number: "仅编号",
  number_team: "编号＋团队",
  event_award_team: "赛事代码＋奖项＋团队",
  number_members: "编号＋获奖人",
  year_event_award_team: "年份＋赛事代码＋奖项＋团队",
  number_award_team: "编号＋奖项＋团队"
};
export interface Rule {
  id?: number;
  name: string;
  version: string;
  pattern: string;
  reset: string;
  start: number;
  year_source: "event" | "issue";
  award_codes: Record<string, string>;
  department: number | null;
  filename: string;
  status: "published" | "draft" | "disabled";
  selectable: boolean;
  is_default: boolean;
}
export interface Selection {
  number_rule: number | null;
  event_code: string;
  event_year: number;
  event_session: number | null;
  number_department: number | null;
  filename: string;
}
export type Preview = {
  examples?: string[];
  filename?: string;
  error?: string;
};
const url = "/api/v1/number-rules/";
export const listRules = (choices = false) =>
  http.get<Rule[], never>(url + (choices ? "choices/" : ""));
export const saveRule = (
  id: number | undefined,
  action: string,
  data: object = {}
) =>
  http.request<Rule>(id ? "put" : "post", id ? url + id + "/" : url, {
    data: { ...data, action }
  });

export function useNumberPreview(payload: Ref<object | null>) {
  const preview = ref<Preview>({});
  const pending = ref(false);
  watch(
    payload,
    (value, _, onCleanup) => {
      preview.value = {};
      pending.value = Boolean(value);
      if (!value) return;
      let ignore = false;
      const timer = setTimeout(async () => {
        try {
          const result = await http.post<Preview, object>(url + "preview/", {
            data: value
          });
          if (!ignore) preview.value = result;
        } catch {
          if (!ignore)
            preview.value = { error: "预览加载失败，请检查配置后重试" };
        } finally {
          if (!ignore) pending.value = false;
        }
      }, 280);
      onCleanup(() => {
        ignore = true;
        clearTimeout(timer);
      });
    },
    { immediate: true, deep: true }
  );
  return { preview, pending };
}
