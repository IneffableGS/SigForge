import { describe, expect, it } from 'vitest';
import { clampPage, pageCount, pageSlice, pageWindow } from '../paging';

describe('paging', () => {
  it('counts pages with an empty list on page 1', () => {
    expect(pageCount(0, 20)).toBe(1);
    expect(pageCount(20, 20)).toBe(1);
    expect(pageCount(21, 20)).toBe(2);
    expect(pageCount(250, 100)).toBe(3);
  });

  it('clamps a page into range', () => {
    expect(clampPage(0, 45, 20)).toBe(1);
    expect(clampPage(9, 45, 20)).toBe(3);
    expect(clampPage(2.7, 45, 20)).toBe(2);
    expect(clampPage(Number.NaN, 45, 20)).toBe(1);
  });

  it('gives the 1-based window shown to the reader', () => {
    expect(pageWindow(1, 20, 0)).toEqual({ start: 0, from: 0, to: 0 });
    expect(pageWindow(3, 20, 45)).toEqual({ start: 40, from: 41, to: 45 });
    expect(pageWindow(7, 50, 45)).toEqual({ start: 0, from: 1, to: 45 });
  });

  it('slices one page of rows', () => {
    const rows = Array.from({ length: 45 }, (_, i) => i);
    expect(pageSlice(rows, 1, 20)).toHaveLength(20);
    expect(pageSlice(rows, 3, 20)).toEqual([40, 41, 42, 43, 44]);
    expect(pageSlice(rows, 99, 20)).toEqual([40, 41, 42, 43, 44]);
  });
});
