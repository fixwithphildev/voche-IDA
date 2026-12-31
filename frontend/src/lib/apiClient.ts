import axios, { AxiosError, type InternalAxiosRequestConfig, type AxiosResponse } from 'axios';
import Cookies from 'universal-cookie';
import { API_BASE } from './api';
import { staffSession } from './staffSession';
import { CONDUCT_REQUIRED_EVENT } from '../pages/Legal/conduct';

const cookies = new Cookies();
const BASE_URL = import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000';

/** The staff area uses the staff login. Without one, a VOCHE admin gets in with their own account. */
const isStaffCall = (url?: string) => !!url?.startsWith(`${API_BASE}/staff/`);

// Long enough for slow internet. A file gets more: 5 MB takes minutes on a weak phone connection
const TIME_LIMIT = 30_000;
const FILE_TIME_LIMIT = 5 * 60_000;

/**
 * Voche Hardened API Client
 * Responsibilities: HTTP transport, cookie-based token injection, error normalization.
 */
export const apiClient = axios.create({
  baseURL: BASE_URL,
  timeout: TIME_LIMIT,
  headers: {
    'Content-Type': 'application/json',
    'Accept': 'application/json',
  },
});

/**
 * Request Interceptor: Attach Bearer Token from Cookies
 */
apiClient.interceptors.request.use(
  (config: InternalAxiosRequestConfig) => {
    try {
      const token = (isStaffCall(config.url) && staffSession.get()) || cookies.get('voche_token');
      if (token && config.headers) {
        config.headers.Authorization = `Bearer ${token}`;
      }
      if (config.data instanceof FormData || config.responseType === 'blob') config.timeout = FILE_TIME_LIMIT;
      return config;
    } catch (err) {
      console.error('[API CLIENT ERROR - REQUEST INTERCEPTOR]', err);
      return config; // Fallback to original config to avoid blocking
    }
  },
  (error: AxiosError) => {
    return Promise.reject(error);
  }
);

/**
 * Response Interceptor: Normalize errors and handle session security
 */
apiClient.interceptors.response.use(
  (response: AxiosResponse) => {
    if (response.status >= 200 && response.status < 300) {
      return response;
    }
    return Promise.reject(new Error(`Unexpected status code: ${response.status}`));
  },
  (error: AxiosError) => {
    try {
      const data = error.response?.data as any;
      // Some errors send details as an object, e.g. { code: 'account_suspended', message, suspended_until }
      const detail = data?.detail && typeof data.detail === 'object' && !Array.isArray(data.detail) ? data.detail : null;

      // 1. Session Invalidation (HTTP 401, or 403 for a suspended account)
      if (isStaffCall(error.config?.url)) {
        // Only the staff login ends: someone's VOCHE account has nothing to do with it
        if (error.response?.status === 401) staffSession.clear();
      } else if (error.response?.status === 401 || detail?.code === 'account_suspended') {
        if (cookies.get('voche_token')) {
          console.warn('Session ended. Purging auth cookie.');
          cookies.remove('voche_token', { path: '/' });
        }
      }

      // They haven't accepted the Code of Conduct yet: ConductDialog asks for it
      if (detail?.code === 'conduct_required') window.dispatchEvent(new Event(CONDUCT_REQUIRED_EVENT));

      // 2. Error Normalization
      // Guard against non-standard error structures
      const normalizedError = {
        status: error.response?.status || 500,
        unreachable: !error.response,
        message: detail?.message || detail?.error?.message || data?.detail || data?.message
          || (!error.response && 'VOCHE could not be reached. Please check your internet connection and try again.')
          || error.message || 'Something went wrong. Please try again later.',
        code: detail?.code ?? detail?.error?.code,
        details: detail,
        originalError: error,
      };
      
      return Promise.reject(normalizedError);
    } catch (err) {
      // Ultimate fallback to prevent client crash
      return Promise.reject({
        status: 500,
        message: 'System critical failure in API transport layer',
        originalError: err
      });
    }
  }
);

export default apiClient;
