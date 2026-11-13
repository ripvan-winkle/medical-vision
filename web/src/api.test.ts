import { afterEach, describe, expect, it, vi } from 'vitest';
import { ApiError, getStatus } from './api';
afterEach(() => vi.unstubAllGlobals());
describe('status client',()=>{
 it('reads a valid response',async()=>{vi.stubGlobal('fetch',vi.fn().mockResolvedValue(new Response('{"status":"ready"}')));expect(await getStatus('/api/ready')).toBe('ready');});
 it('distinguishes HTTP failure',async()=>{vi.stubGlobal('fetch',vi.fn().mockResolvedValue(new Response('',{status:503})));await expect(getStatus('/api/ready')).rejects.toMatchObject({kind:'http',status:503});});
 it('distinguishes invalid data',async()=>{vi.stubGlobal('fetch',vi.fn().mockResolvedValue(new Response('{}')));await expect(getStatus('/api/ready')).rejects.toMatchObject({kind:'invalid'});});
 it('distinguishes network failure',async()=>{vi.stubGlobal('fetch',vi.fn().mockRejectedValue(new TypeError()));await expect(getStatus('/api/health')).rejects.toBeInstanceOf(ApiError);});
});
