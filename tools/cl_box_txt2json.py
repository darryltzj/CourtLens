# Turns ESPN box-score lines into games.json for cl_add_games.py.
# Format: "# YYYY-MM-DD AWAY HOME awaypts homepts", then a team line (tricode), then
# name|MIN|PTS|FGm-a|3Pm-a|FTm-a|REB|AST|TO|STL|BLK|OREB|DREB|PF|+/- per player who played.
# Usage: python3 cl_box_txt2json.py box.txt games.json
import json,sys
games=[];g=None;team=None
for line in open(sys.argv[1]):
    line=line.strip()
    if not line: continue
    if line.startswith('#'):
        _,d,a,h,ap,hp=line.split(); g={'date':d,'away':a,'home':h,'away_pts':int(ap),'home_pts':int(hp),'players':[]}; games.append(g); continue
    if '|' not in line: team=line; continue
    f=line.split('|')
    mk=lambda s:[int(x) for x in s.split('-')]
    fg,tp,ft=mk(f[3]),mk(f[4]),mk(f[5])
    g['players'].append({'name':f[0],'team':team,'min':int(f[1]),'pts':int(f[2]),'fgm':fg[0],'fga':fg[1],'tpm':tp[0],'tpa':tp[1],'ftm':ft[0],'fta':ft[1],
      'reb':int(f[6]),'ast':int(f[7]),'tov':int(f[8]),'stl':int(f[9]),'blk':int(f[10]),'oreb':int(f[11]),'dreb':int(f[12]),'pf':int(f[13]),'pm':int(f[14])})
json.dump(games,open(sys.argv[2],'w'),indent=0)
print(len(games),[len(g['players']) for g in games])
