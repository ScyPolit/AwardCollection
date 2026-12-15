import type {
  Method,
  AxiosError,
  AxiosResponse,
  AxiosRequestConfig
} from "axios";

export type resultType = {
  accessToken?: string;
};

export type RequestMethods = Extract<
  Method,
  "get" | "post" | "put" | "delete" | "patch" | "option" | "head"
>;

export interface HttpClientError extends AxiosError {
  isCancelRequest?: boolean;
}

export interface HttpClientResponse extends AxiosResponse {
  config: HttpClientRequestConfig;
}

export interface HttpClientRequestConfig extends AxiosRequestConfig {
  beforeRequestCallback?: (request: HttpClientRequestConfig) => void;
  beforeResponseCallback?: (response: HttpClientResponse) => void;
}

export default class HttpClient {
  request<T>(
    method: RequestMethods,
    url: string,
    param?: AxiosRequestConfig,
    axiosConfig?: HttpClientRequestConfig
  ): Promise<T>;
  post<T, P>(
    url: string,
    params?: P,
    config?: HttpClientRequestConfig
  ): Promise<T>;
  get<T, P>(
    url: string,
    params?: P,
    config?: HttpClientRequestConfig
  ): Promise<T>;
}
