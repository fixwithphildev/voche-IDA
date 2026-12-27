import { Outlet } from 'react-router-dom';
import { MAIN_ID } from '../utils/pageTitle';

export default function AuthLayout() {
  return (
    <main id={MAIN_ID} tabIndex={-1} className="outline-none">
      <Outlet />
    </main>
  );
}
