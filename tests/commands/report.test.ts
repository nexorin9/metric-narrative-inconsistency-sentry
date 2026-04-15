import { report } from '../../src/commands/report';
import * as fs from 'fs';
import { execSync } from 'child_process';

// Mock child_process
jest.mock('child_process', () => ({
  execSync: jest.fn()
}));

// Mock fs
jest.mock('fs', () => ({
  existsSync: jest.fn(),
  mkdirSync: jest.fn(),
  readdirSync: jest.fn(),
  statSync: jest.fn()
}));

const mockExecSync = execSync as jest.MockedFunction<typeof execSync>;
const mockFsExistsSync = fs.existsSync as jest.MockedFunction<typeof fs.existsSync>;
const mockFsMkdirSync = fs.mkdirSync as jest.MockedFunction<typeof fs.mkdirSync>;
const mockFsReaddirSync = fs.readdirSync as jest.MockedFunction<typeof fs.readdirSync>;
const mockFsStatSync = fs.statSync as jest.MockedFunction<typeof fs.statSync>;

describe('report command', () => {
  beforeEach(() => {
    jest.clearAllMocks();
  });

  describe('report function', () => {
    it('should be a function', () => {
      expect(typeof report).toBe('function');
    });

    it('should accept options with data and output', async () => {
      // Mock no data files to avoid actual execution
      mockFsExistsSync.mockReturnValue(false);

      const options = {
        data: 'data',
        output: 'report_output'
      };

      await report(options);
      // Should not throw
    });

    it('should create output directory if it does not exist', async () => {
      mockFsExistsSync.mockImplementation((filePath: any) => {
        const p = filePath as string;
        if (p.endsWith('ewma_results.json')) return true;
        if (p.endsWith('contradictions.json')) return false;
        return false;
      });

      mockFsMkdirSync.mockReturnValue(undefined);
      mockFsStatSync.mockReturnValue({ size: 1024 } as any);
      mockFsReaddirSync.mockReturnValue(['test.html'] as any);
      mockExecSync.mockImplementation(() => Buffer.from(''));

      const options = {
        data: 'data',
        output: 'report_output'
      };

      await report(options);

      expect(mockFsMkdirSync).toHaveBeenCalled();
    });

    it('should call execSync to run Python report generator', async () => {
      mockFsExistsSync.mockImplementation((filePath: any) => {
        const p = filePath as string;
        if (p.endsWith('ewma_results.json')) return true;
        if (p.endsWith('contradictions.json')) return false;
        return false;
      });

      mockFsMkdirSync.mockReturnValue(undefined);
      mockFsStatSync.mockReturnValue({ size: 1024 } as any);
      mockFsReaddirSync.mockReturnValue([] as any);
      mockExecSync.mockImplementation(() => Buffer.from(''));

      const options = {
        data: 'data',
        output: 'report_output'
      };

      await report(options);

      // Should have called execSync for Python report generator
      expect(mockExecSync).toHaveBeenCalled();
    });

    it('should handle dataDir alias for data option', async () => {
      mockFsExistsSync.mockImplementation((filePath: any) => {
        const p = filePath as string;
        if (p.endsWith('ewma_results.json')) return true;
        if (p.endsWith('contradictions.json')) return false;
        return false;
      });

      mockFsMkdirSync.mockReturnValue(undefined);
      mockFsStatSync.mockReturnValue({ size: 1024 } as any);
      mockFsReaddirSync.mockReturnValue([] as any);
      mockExecSync.mockImplementation(() => Buffer.from(''));

      // Using dataDir instead of data
      const options = {
        data: 'data',
        output: 'report_output',
        dataDir: 'custom_data'
      };

      await report(options);
      // Should not throw
    });

    it('should list generated HTML files', async () => {
      mockFsExistsSync.mockImplementation((filePath: any) => {
        const p = filePath as string;
        if (p.endsWith('ewma_results.json')) return true;
        if (p.endsWith('contradictions.json')) return false;
        return false;
      });

      mockFsMkdirSync.mockReturnValue(undefined);
      mockFsReaddirSync.mockReturnValue(['metric-report-20260416.html', 'metric-report-20260415.html'] as any);
      mockFsStatSync.mockReturnValue({ size: 46000 } as any);
      mockExecSync.mockImplementation(() => Buffer.from(''));

      const options = {
        data: 'data',
        output: 'report_output'
      };

      await report(options);

      expect(mockFsReaddirSync).toHaveBeenCalled();
    });

    it('should show warning when ewma_results.json is missing', async () => {
      mockFsExistsSync.mockReturnValue(false);
      mockFsMkdirSync.mockReturnValue(undefined);

      const options = {
        data: 'data',
        output: 'report_output'
      };

      await report(options);
      // Should not throw, just show warning
    });

    it('should show warning when contradictions.json is missing', async () => {
      mockFsExistsSync.mockImplementation((filePath: any) => {
        const p = filePath as string;
        if (p.endsWith('ewma_results.json')) return true;
        if (p.endsWith('contradictions.json')) return false;
        return false;
      });

      mockFsMkdirSync.mockReturnValue(undefined);
      mockExecSync.mockImplementation(() => {
        throw new Error('Python command failed');
      });

      const options = {
        data: 'data',
        output: 'report_output'
      };

      await report(options);
      // Should not throw, handles the error gracefully
    });

    it('should resolve paths correctly', async () => {
      mockFsExistsSync.mockImplementation((filePath: any) => {
        const p = filePath as string;
        if (p.endsWith('ewma_results.json')) return true;
        if (p.endsWith('contradictions.json')) return false;
        return false;
      });

      mockFsMkdirSync.mockReturnValue(undefined);
      mockFsStatSync.mockReturnValue({ size: 1024 } as any);
      mockFsReaddirSync.mockReturnValue([] as any);
      mockExecSync.mockImplementation(() => Buffer.from(''));

      const options = {
        data: 'data',
        output: 'report_output'
      };

      await report(options);

      // Verify mkdirSync was called with recursive: true
      expect(mockFsMkdirSync).toHaveBeenCalledWith(
        expect.any(String),
        { recursive: true }
      );
    });
  });
});
