import os

def convert_html_to_epub(input_file, output_file, url, authors,serie,index):
    try:
        os.system(f'cmd /c "ebook-convert {input_file} {output_file} --cover {url} --authors {authors} --series {serie} --series-index {index}"')
    except:
        print("Error converting file")

