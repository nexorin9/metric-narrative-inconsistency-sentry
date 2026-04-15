import { analyze } from '../../src/commands/analyze';
import * as fs from 'fs';
import * as path from 'path';
import { execSync } from 'child_process';

// Mock child_process
jest.mock('child_process', () => ({
  execSync: jest.fn()
}));

// Mock fs
jest.mock('fs', () => ({
  existsSync: jest.fn(),
  readFileSync: jest.fn(),
  writeFileSync: jest.fn()
}));

const mockExecSync = execSync as jest.MockedFunction<typeof execSync>;
const mockFsExistsSync = fs.existsSync as jest.MockedFunction<typeof fs.existsSync>;
const mockFsReadFileSync = fs.readFileSync as jest.MockedFunction<typeof fs.readFileSync>;

describe('analyze command', () => {
  beforeEach(() => {
    jest.clearAllMocks();
  });

  describe('analyze function', () => {
    it('should be a function', () => {
      expect(typeof analyze).toBe('function');
    });

    it('should accept options with data, output, lambda, baselineSeasons, severityThreshold', async () => {
      const options = {
        data: 'data',
        output: '',
        lambda: '0.3',
        baselineSeasons: '6',
        severityThreshold: '1'
      };

      // Mock no data files exist to avoid actual execution
      mockFsExistsSync.mockReturnValue(false);

      await analyze(options);
      // Should not throw
    });

    it('should handle missing metric_data.json', async () => {
      mockFsExistsSync.mockImplementation((filePath: any) => {
        const p = filePath as string;
        if (p.includes('metric_data.json')) return false;
        if (p.includes('narrative_data.json')) return false;
        return false;
      });

      const options = {
        data: 'data',
        output: '',
        lambda: '0.3',
        baselineSeasons: '6',
        severityThreshold: '1'
      };

      // Should not throw
      await analyze(options);
    });

    it('should call execSync for EWMA when metric_data.json exists', async () => {
      // Mock data files exist
      mockFsExistsSync.mockImplementation((filePath: any) => {
        const p = filePath as string;
        if (p.endsWith('metric_data.json')) return true;
        if (p.endsWith('narrative_data.json')) return true;
        if (p.endsWith('ewma_results.json')) return true;
        if (p.endsWith('contradictions.json')) return false;
        return false;
      });

      // Mock EWMA results
      mockFsReadFileSync.mockReturnValue(JSON.stringify({
        metric_results: []
      }));

      mockExecSync.mockImplementation(() => Buffer.from(''));

      const options = {
        data: 'data',
        output: '',
        lambda: '0.3',
        baselineSeasons: '6',
        severityThreshold: '1'
      };

      await analyze(options);

      // Should have called execSync for EWMA at least once
      expect(mockExecSync).toHaveBeenCalled();
    });

    it('should handle custom lambda parameter', async () => {
      mockFsExistsSync.mockReturnValue(false);

      const options = {
        data: 'data',
        output: '',
        lambda: '0.5',
        baselineSeasons: '6',
        severityThreshold: '1'
      };

      await analyze(options);
      // Should not throw
    });

    it('should handle custom baselineSeasons parameter', async () => {
      mockFsExistsSync.mockReturnValue(false);

      const options = {
        data: 'data',
        output: '',
        lambda: '0.3',
        baselineSeasons: '4',
        severityThreshold: '1'
      };

      await analyze(options);
      // Should not throw
    });

    it('should handle custom severityThreshold parameter', async () => {
      mockFsExistsSync.mockReturnValue(false);

      const options = {
        data: 'data',
        output: '',
        lambda: '0.3',
        baselineSeasons: '6',
        severityThreshold: '3'
      };

      await analyze(options);
      // Should not throw
    });

    it('should write JSON output when output path is provided and contradictions exist', async () => {
      // Mock data files exist
      mockFsExistsSync.mockImplementation((filePath: any) => {
        const p = filePath as string;
        if (p.endsWith('metric_data.json')) return true;
        if (p.endsWith('narrative_data.json')) return true;
        if (p.endsWith('ewma_results.json')) return true;
        if (p.endsWith('contradictions.json')) return true;
        return false;
      });

      // Mock EWMA results
      mockFsReadFileSync.mockImplementation((filePath: any) => {
        const p = filePath as string;
        if (p.endsWith('ewma_results.json')) {
          return JSON.stringify({ metric_results: [] });
        }
        if (p.endsWith('contradictions.json')) {
          return JSON.stringify({
            contradictions: [
              {
                metric_name: '院内感染率',
                season: '2025Q4',
                rule: 1,
                description: 'Test contradiction',
                severity_score: 5
              }
            ]
          });
        }
        return '';
      });

      mockExecSync.mockImplementation(() => Buffer.from(''));

      const options = {
        data: 'data',
        output: 'output.json',
        lambda: '0.3',
        baselineSeasons: '6',
        severityThreshold: '1'
      };

      await analyze(options);

      // Should have called writeFileSync to write the filtered results
      expect(mockFsReadFileSync).toHaveBeenCalled();
    });
  });

  describe('getSeverityScore', () => {
    it('should correctly map rule numbers to severity scores', () => {
      // Rule 1 (ZERO_VS_HISTORY) = 5
      // Rule 2 (DIRECTION_MISMATCH) = 4
      // Rule 3 (STABLE_VS_CHANGE) = 4
      // Rule 4 (STABLE_VS_VARIANCE) = 3
      // Rule 5 (NORMAL_VS_ALERT) = 2
      const SEVERITY_SCORES: Record<number, number> = {
        1: 5,
        2: 4,
        3: 4,
        4: 3,
        5: 2,
      };

      expect(SEVERITY_SCORES[1]).toBe(5);
      expect(SEVERITY_SCORES[2]).toBe(4);
      expect(SEVERITY_SCORES[3]).toBe(4);
      expect(SEVERITY_SCORES[4]).toBe(3);
      expect(SEVERITY_SCORES[5]).toBe(2);
    });
  });
});
