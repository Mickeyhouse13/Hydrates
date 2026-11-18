import { describe, it, expect, vi, beforeEach } from 'vitest';
import { get, post, del, videoFrameUrl, videoStreamUrl, csvExportUrl } from '../utils/api';

// Mock fetch
const mockFetch = vi.fn();
vi.stubGlobal('fetch', mockFetch);

describe('API utils', () => {
  beforeEach(() => {
    mockFetch.mockReset();
  });

  it('get() calls fetch and returns json', async () => {
    mockFetch.mockResolvedValueOnce({
      ok: true,
      json: () => Promise.resolve({ mode: 'SIMULATION' }),
    });
    const result = await get('/api/mode');
    expect(result).toEqual({ mode: 'SIMULATION' });
    expect(mockFetch).toHaveBeenCalledOnce();
    // URL is resolved to absolute by new URL()
    expect(mockFetch.mock.calls[0][0]).toContain('/api/mode');
  });

  it('post() calls fetch with POST and body', async () => {
    mockFetch.mockResolvedValueOnce({
      ok: true,
      json: () => Promise.resolve({ id: '123' }),
    });
    const result = await post('/api/experiments', { name: 'test' });
    expect(result).toEqual({ id: '123' });
    expect(mockFetch.mock.calls[0][0]).toContain('/api/experiments');
    expect(mockFetch.mock.calls[0][1].method).toBe('POST');
    expect(mockFetch.mock.calls[0][1].body).toBe(JSON.stringify({ name: 'test' }));
  });

  it('del() calls fetch with DELETE', async () => {
    mockFetch.mockResolvedValueOnce({
      ok: true,
      json: () => Promise.resolve({ deleted: true }),
    });
    await del('/api/experiments/123');
    expect(mockFetch.mock.calls[0][1].method).toBe('DELETE');
  });

  it('get() throws on non-ok response', async () => {
    mockFetch.mockResolvedValueOnce({
      ok: false,
      status: 404,
      statusText: 'Not Found',
    });
    await expect(get('/api/nonexistent')).rejects.toThrow('404');
  });

  it('videoFrameUrl returns expected path', () => {
    expect(videoFrameUrl()).toBe('/api/video/frame');
  });

  it('videoStreamUrl returns expected path', () => {
    expect(videoStreamUrl()).toBe('/api/video/stream');
  });

  it('csvExportUrl includes experiment id', () => {
    expect(csvExportUrl('abc123')).toContain('abc123');
  });
});
