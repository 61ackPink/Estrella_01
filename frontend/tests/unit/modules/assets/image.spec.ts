import { describe, expect, it } from 'vitest'

import { getImageThumbnailUrl } from '@/modules/assets/image'

describe('getImageThumbnailUrl', () => {
  it('优先返回缩略图地址', () => {
    expect(getImageThumbnailUrl({
      url: 'https://example.com/original.png',
      thumbnail_url: 'https://example.com/thumbnail.webp',
    })).toBe('https://example.com/thumbnail.webp')
  })

  it('缩略图为空时回退原图地址', () => {
    expect(getImageThumbnailUrl({
      url: 'https://example.com/original.png',
      thumbnail_url: null,
    })).toBe('https://example.com/original.png')
  })
})
