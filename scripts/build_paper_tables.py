"""Generate final-paper tables from verified analysis CSVs and raw run records."""
import csv
import re
from pathlib import Path
from paper_data import data_paths
ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'paper'


def read(path):
    with (ROOT/path).open() as f: return list(csv.DictReader(f))


def table(name,header,rows,columns,caption,wide=False):
    environment = 'table*' if wide else 'table'
    label = 'tab:' + name.replace('_table.tex', '')
    text = '\\begin{' + environment + '}[!t]\n\\centering\n'
    text += '\\caption{' + caption + '}\n\\label{' + label + '}\n'
    text += '\\footnotesize\n\\setlength{\\tabcolsep}{4pt}\n'
    text += '\\begin{tabular}{' + columns + '}\\toprule\n'
    text += header + ' \\\\ \\midrule\n'
    text += '\n'.join(' & '.join(row) + ' \\\\' for row in rows)
    text += '\n\\bottomrule\n\\end{tabular}\n\\end{' + environment + '}\n'
    (OUT/name).write_text(text, newline='\n')


def one(text,pattern):
    match=re.search(pattern,text,re.MULTILINE)
    if not match: raise ValueError('Missing paper evidence: '+pattern)
    return match.group(1)


def main_grid_tables(suite):
    """Graph size, allocated resources, and cache counters at N=24 and N=32."""
    resources=[]; counters=[]
    for n in (24,32):
        for w,variant,bench in (('1','base','gemm_acp_pilot'),('2','tiled2','gemm_tiled2'),('4','tiled4','gemm_tiled4')):
            tag='cache' if variant=='base' else 'accel'
            outputs='outputs-cache' if variant=='base' else 'outputs'
            point=variant+'_n'+str(n)
            summaries=[(suite/stage/point/'model'/outputs/(bench+'_summary')).read_text()
                       for stage in ('fair_results','roi_results','invocation_results')]
            areas={tuple(one(s,'^'+kind+r' Area: (\S+) uM') for kind in ('Total','FU','MEM')) for s in summaries}
            if len(areas)!=1: raise ValueError('Area differs between stages: '+point)
            total,fu,_=(float(value) for value in areas.pop())
            run=suite/'invocation_results'/point
            log=(run/('gem5-'+tag+'.log')).read_text()
            summary=summaries[-1]
            resources.append([str(n),w,f"{int(one(log,r'^Num of Nodes: (\d+)')):,}",
                              f"{int(one(log,r'Total connected nodes: (\d+)')):,}",
                              one(summary,r'^Num of Multipliers \(32-bit\): (\d+)'),
                              one(summary,r'^Num of Registers \(32-bit\): (\d+)'),
                              f'{fu/1e6:.3f}',f'{total/1e6:.3f}'])
            # First block: invocation reset through datapath completion.
            block=(run/('m5out-'+tag)/'stats.txt').read_text().split('End Simulation Statistics')[0]
            def stat(name): return float(one(block,'^'+re.escape(name)+r'\s+(\S+)'))
            prefix='system.'+bench+'_datapath.'
            loads,stores=stat(prefix+'total_dcache_loads'),stat(prefix+'total_dcache_stores')
            latency_samples=stat(prefix+'dcache_latency::samples')
            if latency_samples!=loads+stores: raise ValueError('Cache sample count differs: '+point)
            counters.append([str(n),w,f'{loads:.0f}',f'{stores:,.0f}',
                             f"{stat(prefix+'dcache_latency::mean')/1000:.1f}",
                             f"{stat(prefix+'dcache_queue_time::mean')/1000:.1f}",
                             f"{latency_samples:,.0f}/{stat(prefix+'dcache_queue_time::samples'):,.0f}",
                             f"{stat('system.ruby.l1_cntrl_acc0.L1Dcache.demand_misses'):.0f}"])
    table('resource_table.tex',r'$N$ & $w$ & \shortstack{Graph\\nodes} & \shortstack{Connected\\nodes} & Mult. & Reg. & \shortstack{FU\\(mm$^2$)} & \shortstack{Total\\(mm$^2$)}',
          resources,'rrrrrrrr','Graph size and modeled resources. Multipliers and registers are 32-bit units reported by Aladdin.')
    table('cache_table.tex',r'$N$ & $w$ & Loads & Stores & \shortstack{Access\\(ns)} & \shortstack{Queue\\(ns)} & \shortstack{Samples\\acc./queue} & \shortstack{Demand\\misses}',
          counters,'rrrrrrrr','Accelerator cache counters from invocation to datapath completion, issue limit 4. Access and queue times are means.')


def main():
    data=data_paths()
    width=[r for r in read(data['width']) if int(r['n']) in (24,32)]
    graph=read(data['graph'])
    warm=read(data['warm'])
    table('width_table.tex',r'$N$ & $w$ & \shortstack{Datapath\\(ns)} & \shortstack{Offload\\(ns)} & \shortstack{CPU speedup\\($\times$)} & \shortstack{FU area\\(mm$^2$)} & \shortstack{Memory area\\(mm$^2$)}',
        [[r['n'],r['width'],r['datapath_cycles'],f"{float(r['offload_ns']):.0f}",
          f"{float(r['cpu_speedup']):.3f}",f"{float(r['fu_area_um2'])/1e6:.3f}",
          f"{float(r['mem_area_um2'])/1e6:.3f}"] for r in width], 'rrrrrrr',
        'Main width comparison at $N=24$ and $N=32$. Functional-unit and memory estimates are separate.')
    table('graph_table.tex',r'$w$ & \shortstack{Source $A$\\loads} & \shortstack{Optimized\\$A/B$ loads} & \shortstack{Accepted\\$A/B$ loads} & \shortstack{Accepted\\$C$ stores}',
        [[r['width'],r['source_A_loads'],r['after_connected_Load_A']+'/'+r['after_connected_Load_B'],
          r['accepted_A_load']+'/'+r['accepted_B_load'],r['accepted_C_store']] for r in graph],'rrrrr',
        'Passive diagnostic, $N=24$, issue limit 4. Returned requests equal accepted requests per array.')
    rows=[]
    for case in ('matched','unchanged'):
        for w in ('1','2','4'):
            checked=[r for r in warm if r['input_case']==case and r['width']==w and r['mode']=='correctness']
            timed=[r for r in warm if r['input_case']==case and r['width']==w and r['mode']=='timed']
            if len(checked)!=3 or len(timed)!=3: raise ValueError('Missing paper call evidence')
            rows.append([case,w,'/'.join(f"{float(r['datapath_cycles']):.0f}" for r in checked),
                         '/'.join(f"{float(r['datapath_cycles']):.0f}" for r in timed),
                         '/'.join(f"{int(r['offload_ticks'])/1000:.0f}" for r in timed)])
    table('warm_table.tex',r'Input & $w$ & \shortstack{Checked cycles\\(calls 0/1/2)} & \shortstack{Timed cycles\\(calls 0/1/2)} & \shortstack{Timed offload (ns)\\(calls 0/1/2)}',
          rows,'lrrrr','Three-call $N=24$ diagnostics. Checker and timed harnesses have different cache histories; full per-call checks pass in the checker runs.')
    main_grid_tables(Path(data['width']).parents[1]/'main')
    print(OUT)


if __name__=='__main__': main()
