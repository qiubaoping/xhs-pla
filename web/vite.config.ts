import { defineConfig, loadEnv } from 'vite'
import react from '@vitejs/plugin-react'

export default defineConfig(({ mode }) => {
  // 后端端口允许用环境变量覆盖：8000 经常被本机其它服务占着
  // 用法：PowerShell 里 $env:VITE_API_PORT=8001; npm run dev
  const env = loadEnv(mode, '.', 'VITE_')
  const apiPort = env.VITE_API_PORT ?? '8000'

  return {
    plugins: [react()],
    server: {
      host: '127.0.0.1',
      port: 5173,
      proxy: {
        // 前后端分离开发时把 /api 转发到本地 FastAPI
        '/api': {
          target: `http://127.0.0.1:${apiPort}`,
          changeOrigin: true,
        },
      },
    },
    build: {
      outDir: 'dist',
      emptyOutDir: true,
      chunkSizeWarningLimit: 900,
    },
  }
})
