
import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

export default defineConfig({
  plugins: [react()],

  server: {
    proxy: {
      '/api': {
        target: 'http://127.0.0.1:8010',
        changeOrigin: true
      }
    }
  },

  build: {
    rolldownOptions: {
      output: {
        codeSplitting: {
          groups: [
            {
              name: 'react-vendor',
              test: /node_modules[\\/](react|react-dom|scheduler)[\\/]/,
              priority: 30
            },
            {
              name: 'charts-vendor',
              test: /node_modules[\\/]recharts[\\/]/,
              priority: 20
            },
            {
              name: 'animation-vendor',
              test: /node_modules[\\/]framer-motion[\\/]/,
              priority: 20
            },
            {
              name: 'icons-vendor',
              test: /node_modules[\\/]lucide-react[\\/]/,
              priority: 20
            },
            {
              name: 'routing-vendor',
              test: /node_modules[\\/]react-router-dom[\\/]/,
              priority: 20
            },
            {
              name: 'http-vendor',
              test: /node_modules[\\/]axios[\\/]/,
              priority: 20
            }
          ]
        }
      }
    }
  }
})
