import { execSync } from 'child_process';
import * as fs from 'fs';
import * as path from 'path';
import chalk from 'chalk';
import { t, Lang } from '../i18n';

interface ReportOptions {
  data: string;
  output: string;
  dataDir?: string;
}

export async function report(options: ReportOptions, lang: Lang = 'zh'): Promise<void> {
  // 兼容 data 和 dataDir 两个参数名
  const dataDir = options.dataDir || options.data;
  const outputDir = path.resolve(options.output);

  console.log(chalk.blue.bold(`\n=== ${t('cli.generating_html_report', lang)} ===\n`));
  console.log(chalk.gray(`${t('cli.data_dir', lang)}: ${path.resolve(dataDir)}`));
  console.log(chalk.gray(`${t('cli.report_output_dir', lang)}: ${outputDir}\n`));

  // 创建输出目录
  if (!fs.existsSync(outputDir)) {
    fs.mkdirSync(outputDir, { recursive: true });
  }

  // 调用Python报告生成器
  const ewmaResultsPath = path.join(dataDir, 'ewma_results.json');
  const contradictionsPath = path.join(dataDir, 'contradictions.json');
  const reportCmd = `python -m src.report_generator --ewma-results "${ewmaResultsPath}" --contradictions "${contradictionsPath}" --output-dir "${outputDir}" --lang ${lang}`;

  try {
    console.log(chalk.blue(`${lang === 'zh' ? '正在生成 HTML 报告...' : 'Generating HTML report...'}\n`));
    const result = execSync(reportCmd, { encoding: 'utf-8', stdio: 'pipe' });
    console.log(chalk.green(`✓ ${t('cli.html_report_success', lang)}`));

    // 列出生成的文件
    const files = fs.readdirSync(outputDir).filter(f => f.endsWith('.html'));
    if (files.length > 0) {
      console.log(chalk.gray(`\n${t('cli.generated_files', lang)}:`));
      files.forEach(file => {
        const filePath = path.join(outputDir, file);
        const stats = fs.statSync(filePath);
        const sizeKB = (stats.size / 1024).toFixed(1);
        console.log(chalk.cyan(`  - ${file} (${sizeKB} KB)`));
      });
    }

    // 检查是否需要运行分析
    const ewmaResultsPath = path.join(dataDir, 'ewma_results.json');
    const contradictionsPath = path.join(dataDir, 'contradictions.json');

    if (!fs.existsSync(ewmaResultsPath) || !fs.existsSync(contradictionsPath)) {
      console.log(chalk.yellow(`\n⚠ ${t('cli.warning_missing_data', lang)}`));
      console.log(chalk.gray(`\n${lang === 'zh' ? '提示: 请按顺序执行:' : 'Tip: Please run commands in order:'} ${lang === 'zh' ? '\n  1. metric-narrative analyze -d data\n  2. metric-narrative report -d data -o report_output' : '\n  1. metric-narrative analyze -d data\n  2. metric-narrative report -d data -o report_output'}`));
    }

  } catch (error) {
    console.log(chalk.yellow(`⚠ ${t('cli.html_report_failed', lang)}`));
    console.log(chalk.gray(`\n${lang === 'zh' ? '提示: 请按顺序执行:' : 'Tip: Please run commands in order:'} ${lang === 'zh' ? '\n  1. metric-narrative analyze -d data\n  2. metric-narrative report -d data -o report_output\n' : '\n  1. metric-narrative analyze -d data\n  2. metric-narrative report -d data -o report_output\n'}`));
  }

  console.log();
}
