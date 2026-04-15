import { Colors } from '../../src/utils/colors';
import chalk from 'chalk';

describe('Colors', () => {
  describe('Basic color methods', () => {
    it('should have red static method', () => {
      expect(Colors.red).toBe(chalk.red);
    });

    it('should have green static method', () => {
      expect(Colors.green).toBe(chalk.green);
    });

    it('should have yellow static method', () => {
      expect(Colors.yellow).toBe(chalk.yellow);
    });

    it('should have blue static method', () => {
      expect(Colors.blue).toBe(chalk.blue);
    });

    it('should have magenta static method', () => {
      expect(Colors.magenta).toBe(chalk.magenta);
    });

    it('should have cyan static method', () => {
      expect(Colors.cyan).toBe(chalk.cyan);
    });

    it('should have gray static method', () => {
      expect(Colors.gray).toBe(chalk.gray);
    });

    it('should have white static method', () => {
      expect(Colors.white).toBe(chalk.white);
    });

    it('should have bold static method', () => {
      expect(Colors.bold).toBe(chalk.bold);
    });
  });

  describe('severity', () => {
    it('should return red.bold for score >= 5', () => {
      const result = Colors.severity(5);
      expect(result).toBe(chalk.red.bold);
    });

    it('should return red.bold for score 6 (above 5)', () => {
      const result = Colors.severity(6);
      expect(result).toBe(chalk.red.bold);
    });

    it('should return red for score >= 4 and < 5', () => {
      const result = Colors.severity(4);
      expect(result).toBe(chalk.red);
    });

    it('should return yellow.bold for score >= 3 and < 4', () => {
      const result = Colors.severity(3);
      expect(result).toBe(chalk.yellow.bold);
    });

    it('should return yellow for score >= 2 and < 3', () => {
      const result = Colors.severity(2);
      expect(result).toBe(chalk.yellow);
    });

    it('should return gray for score < 2', () => {
      const result = Colors.severity(1);
      expect(result).toBe(chalk.gray);
    });

    it('should return gray for score 0', () => {
      const result = Colors.severity(0);
      expect(result).toBe(chalk.gray);
    });
  });

  describe('status', () => {
    it('should return green for normal status', () => {
      const result = Colors.status('normal');
      expect(result).toBe(chalk.green);
    });

    it('should return green for within_bounds status', () => {
      const result = Colors.status('within_bounds');
      expect(result).toBe(chalk.green);
    });

    it('should return yellow for warning status', () => {
      const result = Colors.status('warning');
      expect(result).toBe(chalk.yellow);
    });

    it('should return yellow for elevated status', () => {
      const result = Colors.status('elevated');
      expect(result).toBe(chalk.yellow);
    });

    it('should return red for critical status', () => {
      const result = Colors.status('critical');
      expect(result).toBe(chalk.red);
    });

    it('should return red for out_of_bounds status', () => {
      const result = Colors.status('out_of_bounds');
      expect(result).toBe(chalk.red);
    });

    it('should return gray for unknown status', () => {
      const result = Colors.status('unknown');
      expect(result).toBe(chalk.gray);
    });

    it('should be case insensitive for status', () => {
      const result = Colors.status('NORMAL');
      expect(result).toBe(chalk.green);
    });
  });

  describe('metricType', () => {
    it('should return red for infection', () => {
      const result = Colors.metricType('infection');
      expect(result).toBe(chalk.red);
    });

    it('should return red for infection_rate', () => {
      const result = Colors.metricType('infection_rate');
      expect(result).toBe(chalk.red);
    });

    it('should return magenta for critical_value', () => {
      const result = Colors.metricType('critical_value');
      expect(result).toBe(chalk.magenta);
    });

    it('should return magenta for critical_value_report_rate', () => {
      const result = Colors.metricType('critical_value_report_rate');
      expect(result).toBe(chalk.magenta);
    });

    it('should return cyan for prescription', () => {
      const result = Colors.metricType('prescription');
      expect(result).toBe(chalk.cyan);
    });

    it('should return cyan for prescription_quality_rate', () => {
      const result = Colors.metricType('prescription_quality_rate');
      expect(result).toBe(chalk.cyan);
    });

    it('should return yellow for reoperation', () => {
      const result = Colors.metricType('reoperation');
      expect(result).toBe(chalk.yellow);
    });

    it('should return yellow for unplanned_reoperation_rate', () => {
      const result = Colors.metricType('unplanned_reoperation_rate');
      expect(result).toBe(chalk.yellow);
    });

    it('should return blue for vte', () => {
      const result = Colors.metricType('vte');
      expect(result).toBe(chalk.blue);
    });

    it('should return blue for vte_prevention_rate', () => {
      const result = Colors.metricType('vte_prevention_rate');
      expect(result).toBe(chalk.blue);
    });

    it('should return magenta for pressure_ulcer', () => {
      const result = Colors.metricType('pressure_ulcer');
      expect(result).toBe(chalk.magenta);
    });

    it('should return magenta for pressure_ulcer_rate', () => {
      const result = Colors.metricType('pressure_ulcer_rate');
      expect(result).toBe(chalk.magenta);
    });

    it('should return gray for unknown metric type', () => {
      const result = Colors.metricType('unknown_metric');
      expect(result).toBe(chalk.gray);
    });

    it('should be case insensitive for metric type', () => {
      const result = Colors.metricType('INFECTION');
      expect(result).toBe(chalk.red);
    });
  });
});
