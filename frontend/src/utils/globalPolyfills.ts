// 兼容在浏览器中读取 global 的依赖。
if (typeof (window as any).global === "undefined") {
  (window as any).global = window;
}

export {};
