## Pi 5 (framebuffer captures; Skia's was black, see README)

| Capture | Differs from sys-widget (px > 24/255) | Mean abs diff | Max |
|---|---|---|---|
| sys-dev-hsi | 15.58% | 25.81 | 255 |
| sys-widget-gl | 2.91% | 2.86 | 255 |
| sys-cxx | 0.00% | 0.00 | 0 |
| sys-cxx-threads | 0.00% | 0.00 | 0 |
| new-widget | 0.00% | 0.00 | 0 |
| new-dev-hsi | 15.58% | 25.81 | 255 |
| new-quick-painted | 0.00% | 0.16 | 6 |
| new-quick-sg | 3.11% | 2.52 | 221 |
| new-quick-sg-vk | 3.15% | 2.48 | 221 |
| new-quick-widget | 3.15% | 2.48 | 221 |
| new-rhi | 3.30% | 2.95 | 255 |
| new-rhi-vk | 3.30% | 2.95 | 255 |
| new-wgpu | 6.03% | 8.80 | 255 |

## Beelink

| Capture | Differs from sys-widget (px > 24/255) | Mean abs diff | Max |
|---|---|---|---|
| sys-dev-hsi | 16.53% | 26.73 | 255 |
| sys-widget-gl | 3.26% | 2.99 | 255 |
| sys-cxx | 0.00% | 0.00 | 0 |
| sys-cxx-threads | 1.28% | 0.47 | 95 |
| new-widget | 0.00% | 0.00 | 0 |
| new-dev-hsi | 16.53% | 26.73 | 255 |
| new-quick-painted | 1.28% | 0.47 | 95 |
| new-quick-sg | 2.60% | 2.24 | 203 |
| new-quick-sg-vk | 2.60% | 2.24 | 203 |
| new-quick-widget | 2.60% | 2.24 | 203 |
| new-rhi | 3.85% | 3.16 | 255 |
| new-rhi-vk | 3.85% | 3.16 | 255 |
| new-skia | 1.92% | 1.97 | 255 |
| new-wgpu | 3.85% | 3.16 | 255 |
