import Axios, {
  type AxiosInstance,
  type AxiosRequestConfig,
  type CustomParamsSerializer
} from "axios";
import type {
  HttpClientError,
  RequestMethods,
  HttpClientResponse,
  HttpClientRequestConfig
} from "./types.d";
import { stringify } from "qs";
import { getToken, formatToken } from "@/utils/auth";
import { useUserStoreHook } from "@/store/modules/user";
import Cookies from "js-cookie";
import { ElMessage } from "element-plus";

// 相关配置请参考：www.axios-js.com/zh-cn/docs/#axios-request-config-1
const defaultConfig: AxiosRequestConfig = {
  // 请求超时时间
  timeout: 10000,
  withCredentials: true,
  xsrfCookieName: "csrftoken",
  xsrfHeaderName: "X-CSRFToken",
  headers: {
    Accept: "application/json, text/plain, */*",
    "Content-Type": "application/json",
    "X-Requested-With": "XMLHttpRequest"
  },
  // 序列化数组查询参数
  paramsSerializer: {
    serialize: stringify as unknown as CustomParamsSerializer
  }
};

class HttpClient {
  constructor() {
    this.httpInterceptorsRequest();
    this.httpInterceptorsResponse();
  }

  /** `token`过期后，暂存待执行的请求 */
  private static requests = [];

  /** 防止重复刷新`token` */
  private static isRefreshing = false;

  /** 初始化配置对象 */
  private static initConfig: HttpClientRequestConfig = {};

  /** 保存当前`Axios`实例对象 */
  private static axiosInstance: AxiosInstance = Axios.create(defaultConfig);

  /** 重连原始请求 */
  private static retryOriginalRequest(config: HttpClientRequestConfig) {
    return new Promise(resolve => {
      HttpClient.requests.push((token: string) => {
        config.headers["Authorization"] = formatToken(token);
        resolve(config);
      });
    });
  }

  /** 请求拦截 */
  private httpInterceptorsRequest(): void {
    HttpClient.axiosInstance.interceptors.request.use(
      async (config: HttpClientRequestConfig): Promise<any> => {
        const csrfToken = Cookies.get("csrftoken");
        if (csrfToken) config.headers["X-CSRFToken"] = csrfToken;
        // 优先判断post/get等方法是否传入回调，否则执行初始化设置等回调
        if (typeof config.beforeRequestCallback === "function") {
          config.beforeRequestCallback(config);
          return config;
        }
        if (HttpClient.initConfig.beforeRequestCallback) {
          HttpClient.initConfig.beforeRequestCallback(config);
          return config;
        }
        // Django uses a same-origin session cookie. No JWT refresh endpoint exists.
        return config;
      },
      error => {
        return Promise.reject(error);
      }
    );
  }

  /** 响应拦截 */
  private httpInterceptorsResponse(): void {
    const instance = HttpClient.axiosInstance;
    instance.interceptors.response.use(
      (response: HttpClientResponse) => {
        const $config = response.config;
        // 优先判断post/get等方法是否传入回调，否则执行初始化设置等回调
        if (typeof $config.beforeResponseCallback === "function") {
          $config.beforeResponseCallback(response);
          return response.data;
        }
        if (HttpClient.initConfig.beforeResponseCallback) {
          HttpClient.initConfig.beforeResponseCallback(response);
          return response.data;
        }
        return response.data;
      },
      (error: HttpClientError) => {
        const $error = error;
        if (
          ($error as any).response?.status === 403 &&
          $error.config?.url?.split("?")[0] === "/api/v1/auth/me/"
        )
          useUserStoreHook().logOut();
        $error.isCancelRequest = Axios.isCancel($error);
        if (
          !$error.isCancelRequest &&
          !$error.config?.headers?.["X-Quiet-Errors"]
        ) {
          const response = ($error as any).response;
          const body = response?.data;
          const detail =
            typeof body?.detail === "string"
              ? body.detail
              : body && typeof body === "object"
                ? JSON.stringify(body).slice(0, 500)
                : response?.status >= 500
                  ? "服务器暂时繁忙，请稍后重试；如持续出现，请联系管理员"
                  : "请求失败，请检查网络后重试";
          ElMessage.error({ message: detail, duration: 6000, grouping: true });
        }
        return Promise.reject($error);
      }
    );
  }

  /** 通用请求工具函数 */
  public request<T>(
    method: RequestMethods,
    url: string,
    param?: AxiosRequestConfig,
    axiosConfig?: HttpClientRequestConfig
  ): Promise<T> {
    const config = {
      method,
      url,
      ...param,
      ...axiosConfig
    } as HttpClientRequestConfig;

    // 单独处理自定义请求/响应回调
    return new Promise((resolve, reject) => {
      HttpClient.axiosInstance
        .request(config)
        .then((response: undefined) => {
          resolve(response);
        })
        .catch(error => {
          reject(error);
        });
    });
  }

  /** 单独抽离的`post`工具函数 */
  public post<T, P>(
    url: string,
    params?: AxiosRequestConfig<P>,
    config?: HttpClientRequestConfig
  ): Promise<T> {
    return this.request<T>("post", url, params, config);
  }

  /** 单独抽离的`get`工具函数 */
  public get<T, P>(
    url: string,
    params?: AxiosRequestConfig<P>,
    config?: HttpClientRequestConfig
  ): Promise<T> {
    return this.request<T>("get", url, params, config);
  }
}

export const http = new HttpClient();
