import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
import tailwindcss from '@tailwindcss/vite'

// https://vite.dev/config/
export default defineConfig({
  plugins: [react(), tailwindcss()],
  build: {
    rollupOptions: {
      output: {
        // What every page needs, apart from our own code: it rarely changes, so browsers can keep it when we update the site
        manualChunks: id => {
          if (/node_modules[\\/]lucide-react/.test(id)) return 'icons'
          if (/node_modules[\\/](react|react-dom|scheduler|react-router|react-router-dom|@remix-run|@tanstack|@radix-ui|@floating-ui|axios|sonner|tailwind-merge|clsx|class-variance-authority|universal-cookie|react-remove-scroll|aria-hidden)[\\/]/.test(id)) return 'vendor'
        },
      },
    },
  },
})
