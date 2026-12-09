import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';

// The dev server proxies /api to the FastAPI backend so the browser talks to one origin.
export default defineConfig({
  plugins: [react()],
  server: {
    host: '127.0.0.1',
    port: 5180,  // FieldKit: beside UNDM's 5173/8000 (FIELDKIT.md)
    proxy: { '/api': 'http://127.0.0.1:8010' },
  },
});
