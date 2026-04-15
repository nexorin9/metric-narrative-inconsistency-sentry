import chalk from 'chalk';

export class Colors {
  static red = chalk.red;
  static green = chalk.green;
  static yellow = chalk.yellow;
  static blue = chalk.blue;
  static magenta = chalk.magenta;
  static cyan = chalk.cyan;
  static gray = chalk.gray;
  static white = chalk.white;
  static bold = chalk.bold;

  // 严重程度颜色映射 (1-5分)
  static severity(score: number): chalk.Chalk {
    if (score >= 5) return this.red.bold;
    if (score >= 4) return this.red;
    if (score >= 3) return this.yellow.bold;
    if (score >= 2) return this.yellow;
    return this.gray;
  }

  // 状态颜色映射
  static status(status: string): chalk.Chalk {
    switch (status.toLowerCase()) {
      case 'normal':
      case 'within_bounds':
        return this.green;
      case 'warning':
      case 'elevated':
        return this.yellow;
      case 'critical':
      case 'out_of_bounds':
        return this.red;
      default:
        return this.gray;
    }
  }

  // 指标类型颜色
  static metricType(type: string): chalk.Chalk {
    switch (type.toLowerCase()) {
      case 'infection':
      case 'infection_rate':
        return this.red;
      case 'critical_value':
      case 'critical_value_report_rate':
        return this.magenta;
      case 'prescription':
      case 'prescription_quality_rate':
        return this.cyan;
      case 'reoperation':
      case 'unplanned_reoperation_rate':
        return this.yellow;
      case 'vte':
      case 'vte_prevention_rate':
        return this.blue;
      case 'pressure_ulcer':
      case 'pressure_ulcer_rate':
        return this.magenta;
      default:
        return this.gray;
    }
  }
}
