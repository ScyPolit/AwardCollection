<script setup lang="ts">
import { computed, ref, watch } from "vue";
import {
  fileLabels,
  resetLabels,
  useNumberPreview,
  type Rule,
  type Selection
} from "@/api/numbering";
import type { Option } from "@/api/business";
const props = defineProps<{
  rules: Rule[];
  departments: Option[];
  existing: boolean;
}>();
const form = defineModel<Selection>({ required: true });
const options = computed(() =>
  props.rules.filter(
    rule =>
      !rule.department || props.departments.some(d => d.id === rule.department)
  )
);
const rule = computed(() =>
  options.value.find(r => r.id === form.value.number_rule)
);
const depts = computed(() =>
  props.departments.filter(
    d => !rule.value?.department || d.id === rule.value.department
  )
);
const needsDept = computed(() => rule.value?.pattern.includes("{DEPT}"));
const needsSession = computed(() => rule.value?.pattern.includes("{SESSION}"));
const needsEvent = computed(
  () =>
    rule.value?.pattern.includes("{EVENT}") ||
    (form.value.filename || rule.value?.filename || "").includes("event")
);
const count = ref(1),
  award = ref("");
const awards = computed(() => Object.keys(rule.value?.award_codes || {}));
watch(
  [depts, needsDept],
  () => {
    if (!needsDept.value) form.value.number_department = null;
    else if (!depts.value.some(d => d.id === form.value.number_department))
      form.value.number_department =
        depts.value.length === 1 ? depts.value[0].id : null;
  },
  { immediate: true }
);
watch(
  awards,
  () => {
    award.value = awards.value[0] || "";
  },
  { immediate: true }
);
const request = computed(() =>
  rule.value
    ? {
        ...form.value,
        event_session: form.value.event_session || null,
        number_department: form.value.number_department || null,
        count: count.value,
        award_name: award.value
      }
    : null
);
const { preview, pending } = useNumberPreview(request);
const ready = computed(
  () => !!rule.value && !pending.value && !!preview.value.examples?.length
);
defineExpose({ ready });
</script>
<template>
  <section>
    <div class="pair">
      <el-form-item label="编号规则版本" required>
        <el-select v-model="form.number_rule" placeholder="选择已发布版本">
          <el-option
            v-for="item in options"
            :key="item.id"
            :value="item.id!"
            :label="
              item.name +
              ' V' +
              item.version +
              (item.is_default ? '（默认）' : '')
            "
          />
        </el-select>
      </el-form-item>
      <el-form-item label="下载文件名">
        <el-select v-model="form.filename" :empty-values="[null, undefined]">
          <el-option
            value=""
            :label="'沿用规则 · ' + fileLabels[rule?.filename || 'number']"
          />
          <el-option
            v-for="(name, id) in fileLabels"
            :key="id"
            :value="id"
            :label="name"
          />
        </el-select>
      </el-form-item>
      <el-form-item label="赛事代码" :required="needsEvent">
        <el-input
          v-model="form.event_code"
          maxlength="16"
          placeholder="例如 ICAN，同一年内唯一"
          @input="form.event_code = form.event_code.toUpperCase().trim()"
        />
      </el-form-item>
      <el-form-item label="赛事所属年份" required>
        <el-input-number
          v-model="form.event_year"
          :min="1900"
          :max="9999"
          :precision="0"
          controls-position="right"
        />
      </el-form-item>
      <el-form-item v-if="needsDept" label="编号部门" required>
        <el-select
          v-model="form.number_department"
          placeholder="从拟盖章部门中选择"
        >
          <el-option
            v-for="item in depts"
            :key="item.id"
            :value="item.id"
            :label="item.name + ' · ' + item.code"
          />
        </el-select>
      </el-form-item>
      <el-form-item v-if="needsSession" label="赛事届次" required>
        <el-input-number
          v-model="form.event_session"
          :min="1"
          :max="9999"
          :precision="0"
          controls-position="right"
        />
      </el-form-item>
    </div>
    <div class="estimate">
      <p v-if="!rule" class="error">
        当前版本不可用，请检查拟盖章部门并重新选择规则。
      </p>
      <template v-else>
        <div class="line">
          <strong>编号预览</strong>
          <span
            >{{ resetLabels[rule.reset] }} ·
            {{
              rule.year_source === "issue" ? "提交签发年份" : "赛事年份"
            }}</span
          >
        </div>
        <div class="line">
          <el-select
            v-if="awards.length"
            v-model="award"
            size="small"
            aria-label="预览奖项"
            style="width: 150px"
          >
            <el-option
              v-for="name in awards"
              :key="name"
              :value="name"
              :label="name + ' · ' + rule.award_codes[name]"
            />
          </el-select>
          <span>预计发放</span
          ><el-input-number
            v-model="count"
            size="small"
            aria-label="预计发放数量"
            :min="1"
            :max="5000"
            :precision="0"
            style="width: 110px"
          />张
        </div>
        <p v-if="preview.error" class="error">{{ preview.error }}</p>
        <p v-else-if="pending">生成预览中…</p>
        <template v-else-if="preview.examples">
          <code
            >{{ preview.examples[0]
            }}<template v-if="count > 1">
              至 {{ preview.examples[1] }}</template
            ></code
          >
          <p>下载示例　{{ preview.filename }}</p>
        </template>
        <small
          >按示例批次估算，预览不占号。{{
            existing ? "修改只影响未提交的批次。" : "提交会签后锁定版本。"
          }}</small
        >
      </template>
    </div>
  </section>
</template>
<style scoped>
.pair {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 0 16px;
}
.pair > * {
  min-width: 0;
}
.el-input-number {
  width: 100%;
}
.estimate {
  background: var(--el-fill-color-light);
  padding: 13px 16px;
  border-radius: 8px;
  color: var(--el-text-color-regular);
  overflow-wrap: anywhere;
}
.line {
  display: flex;
  gap: 8px;
  flex-wrap: wrap;
  align-items: center;
  margin: 0 0 8px;
}
.line span,
small {
  color: var(--el-text-color-secondary);
  font-size: 13px;
}
code {
  font-size: 16px;
  color: var(--el-color-primary);
}
p {
  margin: 6px 0;
  line-height: 1.5;
}
.error {
  color: var(--el-color-danger);
}
@media (max-width: 560px) {
  .pair {
    grid-template-columns: 1fr;
  }
}
</style>
