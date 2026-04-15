#!/usr/bin/env node

import { Command } from 'commander';
import chalk from 'chalk';
import { analyze } from './commands/analyze';
import { report } from './commands/report';
import { execSync } from 'child_process';
import { resolve } from 'path';
import { t, detectLang, getSupportedLanguages, Lang } from './i18n';

const program = new Command();

// Get supported languages for help text
const langs = getSupportedLanguages();
const langHelp = langs.map(l => `  ${l.code} - ${l.name}`).join('\n');

program
  .name('metric-narrative')
  .description('上报指标「数字正常叙述异常」SPC检测系统 - TypeScript CLI')
  .version('1.0.0');

program
  .command('analyze')
  .description('分析指标数据，检测文本-数值矛盾')
  .option('-d, --data <path>', '数据目录路径（默认: data）', 'data')
  .option('-o, --output <path>', '输出JSON文件路径（可选）', '')
  .option('--lambda <number>', 'EWMA平滑参数，范围0.1-0.5（默认: 0.3）', '0.3')
  .option('--baseline-seasons <number>', '用于训练基线的历史季度数（默认: 6）', '6')
  .option('--severity-threshold <number>', '严重程度阈值1-5，只显示>=此值的矛盾（默认: 1）', '1')
  .option('--lang <code>', `界面语言 (${langs.map(l => l.code).join('|')})`, 'zh')
  .addHelpText('after', `
使用示例:
  node dist/index.js analyze --data=data
  node dist/index.js analyze --lambda=0.2 --baseline-seasons=4
  node dist/index.js analyze --severity-threshold=4
  node dist/index.js analyze --data=data --output=result.json
  node dist/index.js analyze --lang=en`)
  .action(async (options) => {
    try {
      const lang = detectLang(options.lang) as Lang;
      await analyze(options, lang);
    } catch (error) {
      console.error(chalk.red('分析失败:'), error);
      process.exit(1);
    }
  });

program
  .command('report')
  .description('生成HTML可视化报告')
  .option('-d, --data <path>', '数据目录路径（默认: data）', 'data')
  .option('-o, --output <path>', '报告输出目录（默认: report_output）', 'report_output')
  .option('--data-dir <path>', '数据目录路径（兼容旧参数）', 'data')
  .option('--lang <code>', `界面语言 (${langs.map(l => l.code).join('|')})`, 'zh')
  .addHelpText('after', `
使用示例:
  node dist/index.js report --data=data
  node dist/index.js report --data=data --output=my_reports
  node dist/index.js report --lang=en`)
  .action(async (options) => {
    try {
      const lang = detectLang(options.lang) as Lang;
      await report(options, lang);
    } catch (error) {
      console.error(chalk.red('报告生成失败:'), error);
      process.exit(1);
    }
  });

program
  .command('replay')
  .description('启动回放模式，实时监控数据流（调用 Python CLI）')
  .option('--seasons <number>', '生成的季度数（默认: 8）', '8')
  .option('--lambda <number>', 'EWMA平滑参数（默认: 0.3）', '0.3')
  .option('--baseline-seasons <number>', '用于训练基线的历史季度数（默认: 6）', '6')
  .option('--contradiction-rate <number>', '矛盾植入比例（默认: 0.3）', '0.3')
  .option('--interval <number>', '输出间隔秒数（默认: 0.5）', '0.5')
  .option('--config <path>', '指标配置文件路径', '')
  .option('--lang <code>', `界面语言 (${langs.map(l => l.code).join('|')})`, 'zh')
  .addHelpText('after', `
使用示例:
  node dist/index.js replay
  node dist/index.js replay --seasons=4 --interval=0.3
  node dist/index.js replay --contradiction-rate=0.4
  node dist/index.js replay --lang=en`)
  .action((options) => {
    try {
      // 调用 Python CLI 的 replay 命令
      const pythonCmd = 'python';
      const args = [
        '-m', 'src.cli', 'replay',
        '--seasons', String(options.seasons),
        '--lambda', String(options.lambda),
        '--baseline-seasons', String(options.baselineSeasons),
        '--contradiction-rate', String(options.contradictionRate),
        '--replay-interval', String(options.interval),
      ];
      if (options.config) {
        args.push('--config', options.config);
      }
      // Pass language to Python CLI
      const lang = detectLang(options.lang);
      args.push('--lang', lang);

      console.log(chalk.blue('启动回放模式...'));
      console.log(chalk.gray(`执行: ${pythonCmd} ${args.join(' ')}`));

      // 直接执行，不捕获输出，让输出直接显示在终端
      execSync(`${pythonCmd} ${args.join(' ')}`, {
        stdio: 'inherit',
        cwd: resolve(__dirname, '..'),
      });
    } catch (error) {
      // Ctrl+C 会导致 execSync 抛出异常，这是正常的退出方式
      process.exit(0);
    }
  });

program.parse(process.argv);

if (!process.argv.slice(2).length) {
  program.outputHelp();
}
