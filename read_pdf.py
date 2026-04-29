import PyPDF2

with open('docs/AI_Hackathon_2026.pdf', 'rb') as f:
    reader = PyPDF2.PdfReader(f)

    # 读取前 50 页
    full_text = ''
    for page in reader.pages[:50]:
        full_text += page.extract_text()

    # 查找 2.3 节
    lines = full_text.split('\n')

    # 打印所有包含 2.3 的行及其上下文
    found = False
    for i, line in enumerate(lines):
        if '2.3' in line:
            found = True
            print('=== Found 2.3 ===')
            # 打印上下文
            for j in range(max(0, i - 3), min(len(lines), i + 40)):
                print(lines[j])
            print('=' * 60)
            break

    if not found:
        # 打印目录相关内容
        for i, line in enumerate(lines):
            if '2.' in line and len(line) < 50:
                print(f'{i}: {line}')
            if i > 300:
                break
