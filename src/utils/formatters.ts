import chalk from 'chalk';
import { Colors } from './colors';
import { t, Lang } from '../i18n';

interface Contradiction {
  metric_name: string;
  season: string;
  contradiction_type: string;
  description: string;
  numeric_evidence: any;
  text_evidence: string;
  severity_score: number;
}

interface EWMAResult {
  metric_id: string;
  metric_name: string;
  current_value: number;
  ewma_value: number;
  ucl: number;
  lcl: number;
  cl: number;
  is_within_bounds: boolean;
}

interface EWMAData {
  metric_results: Array<{
    metric_id: string;
    metric_name: string;
    baseline: {
      ucl: number;
      lcl: number;
      cl: number;
    };
    current_values: Array<{
      season: string;
      value: number;
      ewma_value: number;
      ucl: number;
      lcl: number;
      cl: number;
      is_within_bounds: boolean;
    }>;
  }>;
}

// Rule descriptions for i18n
function getRuleDescription(rule: number, lang: Lang): string {
  const descriptions: Record<number, { zh: string; en: string }> = {
    1: { zh: '0例与历史非零', en: 'Zero vs History' },
    2: { zh: '方向矛盾', en: 'Direction Mismatch' },
    3: { zh: '变化幅度矛盾', en: 'Stable vs Change' },
    4: { zh: '标准差异常', en: 'Variance Anomaly' },
    5: { zh: '正常vs告警', en: 'Normal vs Alert' },
  };
  return descriptions[rule]?.[lang] || descriptions[rule]?.zh || `Rule${rule}`;
}

export function formatEWMA(data: EWMAData | EWMAResult[] | string, lang: Lang = 'zh'): void {
  let ewmaData: EWMAData | EWMAResult[];

  if (typeof data === 'string') {
    try {
      ewmaData = JSON.parse(data);
    } catch {
      console.log(chalk.yellow(lang === 'zh' ? 'EWMA数据解析失败' : 'EWMA data parsing failed'));
      return;
    }
  } else {
    ewmaData = data;
  }

  // Check for new nested structure
  if ('metric_results' in ewmaData) {
    const results = ewmaData.metric_results;
    if (!results || results.length === 0) {
      console.log(chalk.yellow(lang === 'zh' ? '无EWMA数据' : 'No EWMA data'));
      return;
    }

    const headers = [
      chalk.bold.cyan(t('cli.metric_name', lang).padEnd(18)),
      chalk.bold.cyan(t('cli.quarter', lang).padEnd(10)),
      chalk.bold.cyan(t('cli.current_value', lang).padEnd(10)),
      chalk.bold.cyan(t('cli.ewma_value', lang).padEnd(10)),
      chalk.bold.cyan(t('cli.ucl', lang).padEnd(10)),
      chalk.bold.cyan(t('cli.lcl', lang).padEnd(10)),
      chalk.bold.cyan(t('cli.cl', lang).padEnd(10)),
      chalk.bold.cyan(t('cli.status', lang)),
    ];

    console.log(headers.join(''));
    console.log(chalk.gray('-'.repeat(100)));

    results.forEach((metric) => {
      metric.current_values.forEach((cv) => {
        const status = cv.is_within_bounds
          ? t('cli.status_within', lang)
          : t('cli.status_outside', lang);
        const statusColor = cv.is_within_bounds ? Colors.green : Colors.red;

        console.log(
          Colors.metricType(metric.metric_name)(metric.metric_name.padEnd(18)) +
          chalk.white(cv.season.padEnd(10)) +
          chalk.white(cv.value.toFixed(4).padEnd(10)) +
          chalk.white(cv.ewma_value.toFixed(4).padEnd(10)) +
          chalk.gray(cv.ucl.toFixed(4).padEnd(10)) +
          chalk.gray(cv.lcl.toFixed(4).padEnd(10)) +
          chalk.gray(cv.cl.toFixed(4).padEnd(10)) +
          statusColor(status)
        );
      });
    });

    console.log();
    return;
  }

  // Old structure (array)
  if (!Array.isArray(ewmaData) || ewmaData.length === 0) {
    console.log(chalk.yellow(lang === 'zh' ? '无EWMA数据' : 'No EWMA data'));
    return;
  }

  const headers = [
    chalk.bold.cyan(t('cli.metric_name', lang).padEnd(18)),
    chalk.bold.cyan(t('cli.current_value', lang).padEnd(10)),
    chalk.bold.cyan(t('cli.ewma_value', lang).padEnd(10)),
    chalk.bold.cyan(t('cli.ucl', lang).padEnd(10)),
    chalk.bold.cyan(t('cli.lcl', lang).padEnd(10)),
    chalk.bold.cyan(t('cli.cl', lang).padEnd(10)),
    chalk.bold.cyan(t('cli.status', lang)),
  ];

  console.log(headers.join(''));
  console.log(chalk.gray('-'.repeat(90)));

  ewmaData.forEach((item: EWMAResult) => {
    const status = item.is_within_bounds
      ? t('cli.status_within', lang)
      : t('cli.status_outside', lang);
    const statusColor = item.is_within_bounds ? Colors.green : Colors.red;

    console.log(
      Colors.metricType(item.metric_name)(item.metric_name.padEnd(18)) +
      chalk.white(item.current_value.toFixed(4).padEnd(10)) +
      chalk.white(item.ewma_value.toFixed(4).padEnd(10)) +
      chalk.gray(item.ucl.toFixed(4).padEnd(10)) +
      chalk.gray(item.lcl.toFixed(4).padEnd(10)) +
      chalk.gray(item.cl.toFixed(4).padEnd(10)) +
      statusColor(status)
    );
  });

  console.log();
}

export function formatContradiction(c: Contradiction, index: number, lang: Lang = 'zh'): void {
  const severityLabel = `${t('cli.severity', lang)}: ${c.severity_score}/5`;
  const severityColor = Colors.severity(c.severity_score);

  console.log(chalk.bold.red(`\n[${index}] ${c.metric_name} - ${c.season}`));
  console.log(severityColor(severityLabel));
  console.log(chalk.red(`${t('cli.contradiction_type', lang)}: ${c.contradiction_type}`));
  console.log(chalk.yellow(`\n${t('cli.description', lang)}: ${c.description}`));

  if (c.numeric_evidence) {
    console.log(chalk.cyan(`\n${t('cli.numeric_evidence', lang)}:`));
    if (typeof c.numeric_evidence === 'object') {
      Object.entries(c.numeric_evidence).forEach(([key, value]) => {
        console.log(chalk.gray(`  ${key}: ${value}`));
      });
    } else {
      console.log(chalk.gray(`  ${c.numeric_evidence}`));
    }
  }

  console.log(chalk.magenta(`\n${t('cli.text_evidence', lang)}: "${c.text_evidence}"`));
  console.log(chalk.gray('-'.repeat(70)));
}

export function formatSummary(contradictions: Contradiction[], lang: Lang = 'zh'): void {
  console.log(chalk.bold.blue(`\n=== ${t('cli.summary_statistics', lang)} ===`));

  const total = contradictions.length;
  if (total === 0) {
    console.log(chalk.green(`✓ ${lang === 'zh' ? '未检测到矛盾' : 'No contradictions detected'}`));
    return;
  }

  // Severity distribution
  const severityDist: Record<number, number> = {};
  contradictions.forEach(c => {
    severityDist[c.severity_score] = (severityDist[c.severity_score] || 0) + 1;
  });

  const totalLabel = lang === 'zh' ? '矛盾总数' : 'Total Contradictions';
  console.log(chalk.white(`${totalLabel}: ${total}`));

  const severityDistLabel = lang === 'zh' ? '严重程度分布' : 'Severity Distribution';
  console.log(chalk.gray(`${severityDistLabel}:`));

  [5, 4, 3, 2, 1].forEach(score => {
    if (severityDist[score]) {
      const bar = '█'.repeat(severityDist[score]);
      const color = Colors.severity(score);
      const scoreLabel = lang === 'zh'
        ? { 5: '严重', 4: '较高', 3: '中等', 2: '一般', 1: '轻微' }[score]
        : { 5: 'Severe', 4: 'High', 3: 'Medium', 2: 'General', 1: 'Mild' }[score];
      console.log(color(`  ${score}${lang === 'zh' ? '分' : 'pts'}: ${bar} (${severityDist[score]})`));
    }
  });

  // Metric distribution
  const metricDist: Record<string, number> = {};
  contradictions.forEach(c => {
    metricDist[c.metric_name] = (metricDist[c.metric_name] || 0) + 1;
  });

  const metricDistLabel = lang === 'zh' ? '矛盾指标分布' : 'Metric Distribution';
  console.log(chalk.gray(`\n${metricDistLabel}:`));
  Object.entries(metricDist)
    .sort((a, b) => b[1] - a[1])
    .forEach(([name, count]) => {
      console.log(chalk.cyan(`  ${name}: ${count}`));
    });

  console.log();
}
