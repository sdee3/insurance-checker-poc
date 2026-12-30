import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

// https://vite.dev/config/
export default defineConfig({
  plugins: [react()],
  server: {
    // Fixture JSON lives one level above the Vite project root.
    fs: { allow: ['..'] },
  },
})
