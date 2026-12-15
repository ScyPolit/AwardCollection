<script setup lang="ts">
import { computed, onMounted, ref } from "vue";
import { ElMessage, ElMessageBox } from "element-plus";
import { listDepartments, type Option } from "@/api/business";
import {
  listRules,
  saveRule,
  resetLabels,
  fileLabels,
  useNumberPreview,
  type Rule
} from "@/api/numbering";

const rows = ref<Rule[]>([]),
  departments = ref<Option[]>([]);
const busy = ref(false),
  loading = ref(false),
  open = ref(false),
  viewOnly = ref(false);
const labels = { published: "已发布", disabled: "已停用", draft: "草稿" };
const tokens = [
  ["学校 USTH", "{SCHOOL}"],
  ["赛事", "{EVENT}"],
  ["部门", "{DEPT}"],
  ["四位年份", "{YYYY}"],
  ["两位年份", "{YY}"],
  ["月", "{MM}"],
  ["日", "{DD}"],
  ["届次", "{SESSION}"],
  ["批次", "{BATCH}"],
  ["奖项", "{AWARD}"],
  ["流水号", "{SEQ:4}"],
  ["校验码", "{CHECK}"],
  ["短横线", "-"]
];
const awards = {
  特等奖: "S",
  一等奖: "A",
  二等奖: "B",
  三等奖: "C",
  优秀奖: "D",
  优秀指导教师: "T",
  优秀组织奖: "O"
};
function blank(): Rule {
  return {
    name: "",
    version: "1.0",
    pattern: "{YYYY}-{EVENT}-{SEQ:4}",
    department: null,
    year_source: "event",
    start: 1,
    filename: "number",
    reset: "event",
    award_codes: {},
    status: "draft",
    selectable: true,
    is_default: false
  };
}
const form = ref<Rule>(blank());
const mapping = ref<[string, string][]>([]);
const hasAwards = computed(() => form.value.pattern.includes("{AWARD}"));
const width = computed({
  get: () => Number(form.value.pattern.match(/\{SEQ:(\d+)\}/)?.[1] || 4),
  set: (size: number) => {
    if (size)
      form.value.pattern = form.value.pattern.replace(
        /\{SEQ:\d+\}/,
        "{SEQ:" + size + "}"
      );
  }
});
const payload = computed(() => ({
  ...form.value,
  department: form.value.department || null,
  award_codes: hasAwards.value ? Object.fromEntries(mapping.value) : {}
}));
const invalidMap = computed(
  () =>
    hasAwards.value &&
    (mapping.value.some(([name, code]) => !name.trim() || !code) ||
      Object.keys(payload.value.award_codes).length !== mapping.value.length)
);
const { preview, pending } = useNumberPreview(
  computed(() =>
    open.value
      ? { rule: { ...payload.value, name: form.value.name || "预览" } }
      : null
  )
);
const valid = computed(
  () =>
    !pending.value &&
    preview.value.examples?.length &&
    !invalidMap.value &&
    !!form.value.name.trim()
);
const deptLabel = (id: number | null) =>
  id ? departments.value.find(d => d.id === id)?.name || "已移除部门" : "全校";
async function load() {
  loading.value = true;
  try {
    [rows.value, departments.value] = await Promise.all([
      listRules(),
      listDepartments()
    ]);
  } finally {
    loading.value = false;
  }
}
function edit(row?: Rule, copy = false) {
  const model = row ? { ...row } : blank();
  if (copy) {
    const versions = rows.value.filter(
      r =>
        r.name === model.name &&
        r.version.split(".")[0] === model.version.split(".")[0]
    );
    model.version =
      model.version.split(".")[0] +
      "." +
      (Math.max(...versions.map(r => Number(r.version.split(".")[1]))) + 1);
    model.id = undefined;
    model.status = "draft";
    model.is_default = false;
  }
  form.value = model;
  mapping.value = Object.entries(
    Object.keys(model.award_codes).length ? model.award_codes : awards
  );
  viewOnly.value = model.status !== "draft";
  open.value = true;
}
async function save(action: string, row?: Rule) {
  if (busy.value) return;
  if (!row && !valid.value) return;
  if (action === "disable" || action === "publish") {
    const message =
      action === "disable"
        ? "当前使用此版本的竞赛需另选规则后才能提交新批次。已提交批次不受影响。"
        : "发布后规则内容将锁定。后续修改需新建版本。";
    try {
      await ElMessageBox.confirm(
        message,
        action === "disable" ? "停用版本" : "发布规则",
        { confirmButtonText: "确认", cancelButtonText: "取消" }
      );
    } catch {
      return;
    }
  }
  busy.value = true;
  try {
    await saveRule(row?.id ?? form.value.id, action, row ? {} : payload.value);
    open.value = false;
    ElMessage.success("编号规则已更新");
    await load();
  } finally {
    busy.value = false;
  }
}
onMounted(load);
</script>
<template>
  <div class="business-page rules">
    <header>
      <div>
        <h2>证书编号规则</h2>
        <p>校级统一管理版本。竞赛负责人可在竞赛管理中选择，提交会签时锁定。</p>
      </div>
      <el-button type="primary" @click="edit()">新增规则</el-button>
    </header>
    <el-table v-loading="loading" :data="rows" border row-key="id">
      <el-table-column label="规则 / 版本" min-width="200">
        <template #default="{ row }"
          ><el-button type="primary" link @click="edit(row as Rule)"
            >{{ row.name }} V{{ row.version }}</el-button
          >
          <el-tag v-if="row.is_default" size="small" class="badge"
            >默认</el-tag
          ></template
        >
      </el-table-column>
      <el-table-column label="编号格式" min-width="240"
        ><template #default="{ row }"
          ><code>{{ row.pattern }}</code></template
        ></el-table-column
      >
      <el-table-column label="流水号范围" min-width="140"
        ><template #default="{ row }">{{
          resetLabels[row.reset]
        }}</template></el-table-column
      >
      <el-table-column label="适用范围" min-width="120"
        ><template #default="{ row }">{{
          row.selectable ? deptLabel(row.department) : "仅超管"
        }}</template></el-table-column
      >
      <el-table-column label="状态" width="92"
        ><template #default="{ row }"
          ><el-tag
            :type="
              row.status === 'published'
                ? 'success'
                : row.status === 'draft'
                  ? 'warning'
                  : 'info'
            "
            >{{ labels[(row as Rule).status] }}</el-tag
          ></template
        ></el-table-column
      >
      <el-table-column label="操作" min-width="210"
        ><template #default="{ row }">
          <el-button
            v-if="row.status === 'draft'"
            type="primary"
            link
            @click="edit(row as Rule)"
            >编辑草稿</el-button
          >
          <template v-else>
            <el-button type="primary" link @click="edit(row as Rule, true)"
              >新建版本</el-button
            >
            <el-button
              v-if="row.status === 'disabled'"
              type="primary"
              link
              :disabled="busy"
              @click="save('enable', row as Rule)"
              >启用</el-button
            >
            <template v-else-if="!row.is_default">
              <el-button
                v-if="row.selectable && !row.department"
                link
                :disabled="busy"
                @click="save('default', row as Rule)"
                >设为默认</el-button
              >
              <el-button
                type="danger"
                link
                :disabled="busy"
                @click="save('disable', row as Rule)"
                >停用</el-button
              >
            </template>
          </template>
        </template></el-table-column
      >
    </el-table>
    <el-drawer
      v-model="open"
      :title="viewOnly ? '规则详情' : form.id ? '编辑草稿' : '新增编号规则'"
      size="min(700px, 97vw)"
      :close-on-click-modal="!busy"
      destroy-on-close
    >
      <el-form label-position="top" :disabled="viewOnly || busy">
        <div class="pair">
          <el-form-item label="规则名称" required
            ><el-input
              v-model="form.name"
              maxlength="64"
              placeholder="例如 校赛标准规则"
          /></el-form-item>
          <el-form-item label="版本号" required
            ><el-input v-model="form.version" maxlength="11" placeholder="1.0"
              ><template #prepend>V</template></el-input
            ></el-form-item
          >
          <el-form-item label="适用范围"
            ><el-select
              v-model="form.department"
              clearable
              placeholder="全校"
              @change="form.is_default = false"
            >
              <el-option
                v-for="item in departments"
                :key="item.id"
                :label="item.name"
                :value="item.id"
              /> </el-select
          ></el-form-item>
          <el-form-item label="年份来源"
            ><el-select v-model="form.year_source"
              ><el-option value="event" label="赛事所属年份" /><el-option
                value="issue"
                label="提交签发年份" /></el-select
          ></el-form-item>
        </div>
        <el-form-item label="编号格式" required>
          <el-input
            v-model="form.pattern"
            maxlength="160"
            clearable
            @change="form.pattern = form.pattern.trim().toUpperCase()"
          />
          <div class="tokens" v-if="!viewOnly">
            <el-button
              v-for="[name, token] in tokens"
              :key="token"
              size="small"
              @click="form.pattern += token"
              >{{ name }}</el-button
            >
          </div>
          <small
            >可点击字段追加，也可直接输入固定字母和数字。最终编号最长 32
            位。</small
          >
        </el-form-item>
        <div class="triple">
          <el-form-item label="流水号范围"
            ><el-select v-model="form.reset"
              ><el-option
                v-for="(name, id) in resetLabels"
                :key="id"
                :label="name"
                :value="id" /></el-select
          ></el-form-item>
          <el-form-item label="起始值"
            ><el-input-number
              v-model="form.start"
              :min="1"
              :precision="0"
              :max="999999999999"
              controls-position="right"
          /></el-form-item>
          <el-form-item label="流水号位数"
            ><el-input-number
              v-model="width"
              :min="1"
              :max="12"
              :precision="0"
              controls-position="right"
          /></el-form-item>
        </div>
        <el-form-item v-if="hasAwards" label="奖项代码">
          <div class="mapping" v-for="(item, index) in mapping" :key="index">
            <el-input
              v-model="item[0]"
              placeholder="奖项名称"
              maxlength="160"
            />
            <el-input
              v-model="item[1]"
              placeholder="代码"
              maxlength="12"
              @input="item[1] = item[1].toUpperCase()"
            />
            <el-button
              v-if="!viewOnly"
              link
              type="danger"
              @click="mapping.splice(index, 1)"
              >删除</el-button
            >
          </div>
          <el-button
            v-if="!viewOnly"
            link
            type="primary"
            @click="mapping.push(['', ''])"
            >＋ 添加奖项</el-button
          >
        </el-form-item>
        <el-form-item label="默认下载文件名"
          ><el-select v-model="form.filename"
            ><el-option
              v-for="(name, id) in fileLabels"
              :key="id"
              :label="name"
              :value="id" /></el-select
        ></el-form-item>
        <el-checkbox v-model="form.selectable" @change="form.is_default = false"
          >允许竞赛负责人选择</el-checkbox
        >
        <el-checkbox
          v-if="form.selectable && !form.department"
          v-model="form.is_default"
          >发布后设为默认</el-checkbox
        >
      </el-form>
      <section class="sample">
        <strong>起始编号预览</strong>
        <p v-if="invalidMap || preview.error" class="error">
          {{
            invalidMap ? "请补全奖项和代码，奖项名称不能重复" : preview.error
          }}
        </p>
        <p v-else-if="pending">生成预览中…</p>
        <template v-else
          ><code v-for="item in preview.examples" :key="item">{{ item }}</code>
          <p>下载示例　{{ preview.filename }}</p></template
        >
        <small>已有流水接续发号。预览不占用编号，实际编号以签发为准。</small>
      </section>
      <template #footer>
        <el-button :disabled="busy" @click="open = false">{{
          viewOnly ? "关闭" : "取消"
        }}</el-button>
        <el-button v-if="viewOnly" type="primary" @click="edit(form, true)"
          >新建版本</el-button
        >
        <template v-else>
          <el-button :disabled="!valid || busy" @click="save('draft')"
            >保存草稿</el-button
          >
          <el-button
            type="primary"
            :disabled="!valid"
            :loading="busy"
            @click="save('publish')"
            >发布规则</el-button
          >
        </template>
      </template>
    </el-drawer>
  </div>
</template>
<style scoped>
.rules {
  padding: 20px;
}
header,
.tokens,
.mapping {
  display: flex;
  align-items: center;
  gap: 8px;
}
header {
  justify-content: space-between;
  margin-bottom: 18px;
}
h2 {
  font-size: 20px;
  margin: 0;
}
small,
p {
  color: var(--el-text-color-secondary);
  line-height: 1.65;
}
p {
  margin: 6px 0 0;
}
.badge {
  margin-left: 8px;
}
code {
  overflow-wrap: anywhere;
}
.pair,
.triple {
  display: grid;
  gap: 0 16px;
  grid-template-columns: 1fr 1fr;
}
.triple {
  grid-template-columns: 1.5fr 1fr 1fr;
}
.triple > * {
  min-width: 0;
}
.el-input-number {
  width: 100%;
}
.tokens {
  flex-wrap: wrap;
  margin: 10px 0 4px;
}
.tokens .el-button {
  margin: 0;
}
.mapping {
  width: 100%;
  margin: 3px 0;
}
.sample {
  padding: 16px 18px;
  background: var(--el-fill-color-light);
  border-radius: 8px;
  margin-top: 16px;
  overflow-wrap: anywhere;
}
.sample code {
  display: block;
  color: var(--el-color-primary);
  font-size: 16px;
  margin-top: 6px;
}
.error {
  color: var(--el-color-danger);
}
@media (max-width: 560px) {
  .pair,
  .triple {
    grid-template-columns: 1fr;
  }
}
</style>
