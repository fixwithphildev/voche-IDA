import Cookies from 'universal-cookie';

/** The staff area has its own login (/staff/login), apart from someone's VOCHE account. */
const COOKIE = 'voche_staff_token';
const cookies = new Cookies();

export const staffSession = {
  get: (): string | undefined => cookies.get(COOKIE),
  save: (token: string, seconds: number) =>
    cookies.set(COOKIE, token, { path: '/', maxAge: seconds, secure: true, sameSite: 'strict' }),
  clear: () => cookies.remove(COOKIE, { path: '/' }),
};
