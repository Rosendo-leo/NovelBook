from bs4 import BeautifulSoup
import requests,os
from sim import convert_html_to_epub
import time
a=[]
name=input("nome da obra(perfeitamente escrito): ")
volumes=int(input("n de volumes:"))
nomesvol=[input(f"Nome do volume {i+1}: ")for i in range(volumes)]
capitulos=[int(input(f"cap que acaba o volume {i+1}: "))for i in range(volumes)]
capas=[input(f"URL da capa {i+1}: ")for i in range(volumes)]
caminho=input("caminho onde vai ficar: ")
penis=name
name=name.lower().replace(" ","-")
x=f"""<!DOCTYPE html>
    <html lang="pt-br">
    <head>
        <meta charset="UTF-8">
        <title>{penis} - {nomesvol[0]}</title>
    </head>
    <body>
        """

for i in range(1,capitulos[0]+1):
        r = requests.get(f"https://centralnovel.com/{name}-capitulo-{i}/")
        soup = BeautifulSoup(r.content, "html.parser")
        
        #print(soup.select_one('div[class^="epcontent entry-content"]'))
        x+=(soup.select_one('h1[class^="entry-title"]').prettify(formatter='html').replace(' class="entry-title" itemprop="headline"',' class="chapter"').replace("</h1>"," - ")+soup.select_one('div[class^="cat-series"]').prettify(formatter='html').replace('<div class="cat-series">',"").replace("</div>","")+"</h1>"+soup.select_one('div[class^="epcontent entry-content"]').prettify(formatter='html5').replace("\u3137","C")+"<br>")
        print(f"foi o cap{i}")
x+="""</body>
</html>
"""
x=x.replace(f"{penis} &ndash; ","")
with open(f"{caminho}\\volume1.html","w") as f:
    f.write(x)
if volumes>1:
     for i in range(1,len(capitulos)):
            x=f"""<!DOCTYPE html>
    <html lang="pt-br">
    <head>
        <meta charset="UTF-8">
        <title>{penis} - {nomesvol[i]}</title>
    </head>
    <body>
        """
            for j in range(capitulos[i-1]+1,capitulos[i]+1):
                r = requests.get(f"https://centralnovel.com/{name}-capitulo-{j}/")
                soup = BeautifulSoup(r.content, "html.parser")
                
                #print(soup.select_one('div[class^="epcontent entry-content"]'))
                x+=(soup.select_one('h1[class^="entry-title"]').prettify(formatter='html').replace(' class="entry-title" itemprop="headline"',' class="chapter"').replace("</h1>"," - ")+soup.select_one('div[class^="cat-series"]').prettify(formatter='html').replace('<div class="cat-series">',"").replace("</div>","")+"</h1>"+soup.select_one('div[class^="epcontent entry-content"]').prettify(formatter='html5').replace("\u3137","C")+"<br>")
                print(f"foi o cap{j}")
            x+="""</body>
</html>
"""         
            x=x.replace(f"{penis} &ndash; ","")
            with open(f"{caminho}\\volume{i+1}.html","w") as f:
                f.write(x)


r=requests.get(f"https://centralnovel.com/series/{name}/")
soup=BeautifulSoup(r.content,"html.parser")
simba=soup.find(class_="spe")
for i,p in enumerate(simba):
    if i ==5:
        autor=p.text.replace("Autor: ","").replace(",,",",").replace(" ","")
        break
for i in range(volumes):
    convert_html_to_epub(f"{caminho}\\volume{i+1}.html",f"{caminho}\\volume{i+1}.epub",capas[i],authors=autor,serie=penis.replace(" ","_"),index=i+1)

