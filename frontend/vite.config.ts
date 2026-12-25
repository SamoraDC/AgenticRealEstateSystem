import { fileURLToPath } from 'node:url';
import react from '@vitejs/plugin-react';
import { defineConfig } from 'vite';

const here = (path: string) => fileURLToPath(new URL(path, import.meta.url));
const api = 'http://127.0.0.1:8000';

export default defineConfig({
  plugins: [react()],
  resolve: { alias: { '@': here('./src') } },
  server: {
    port: 3000,
    proxy: { '/api': api, '/dashboard': api },
    // The names of types and amenities are shared with the agents
    fs: { allow: [here('.'), here('../app/texts')] },
  },
});
