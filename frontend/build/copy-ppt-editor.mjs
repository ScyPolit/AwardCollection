import { cpSync } from 'node:fs';
cpSync(new URL('../ppt-editor/dist/',import.meta.url),new URL('../dist/ppt-editor/',import.meta.url),{recursive:true});
for (const icon of ['school-emblem.svg', 'favicon.ico']) {
  cpSync(new URL(`../public/${icon}`, import.meta.url), new URL(`../dist/ppt-editor/${icon}`, import.meta.url));
}
