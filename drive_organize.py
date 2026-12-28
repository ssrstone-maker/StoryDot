"""Drive storage preferences and explicit, per-work moves. GUI thread owns SQLite."""
from ui import *
import drive_folders as folders
from drive_sync import valid
from datetime import datetime
import time

class FolderRow(QStyledItemDelegate):
    """Wrap unbroken names for display only. Never edit the approved path."""
    def sizeHint(self,option,index):
        size=super().sizeHint(option,index)
        size.setWidth(min(size.width(),self.parent().viewport().width()))
        return size

    def initStyleOption(self,option,index):
        super().initStyleOption(option,index)
        # Leave room for the check mark, item padding and a scrollbar that
        # can appear after the first layout pass.
        width=max(50,self.parent().viewport().width()-max(92,option.fontMetrics.height()*5))
        lines=[]
        for part in option.text.replace('\u2028','\n').split('\n'):
            if option.fontMetrics.horizontalAdvance(part)<=width:
                lines.append(part)
                continue
            layout=QTextLayout(part,option.font)
            mode=QTextOption()
            mode.setWrapMode(QTextOption.WrapAtWordBoundaryOrAnywhere)
            layout.setTextOption(mode)
            layout.beginLayout()
            while (line:=layout.createLine()).isValid():
                line.setLineWidth(width)
            layout.endLayout()
            # Qt measures text offsets in UTF-16 units, including emoji.
            data=part.encode('utf-16-le')
            for i in range(layout.lineCount()):
                line=layout.lineAt(i)
                start=line.textStart()*2
                lines.append(data[start:start+line.textLength()*2].decode('utf-16-le'))
        option.text='\u2028'.join(lines)

class Organization:
    def locationKey(self):
        return 'driveSaveTo.'+folders.storage(self.a).name

    def storageCaption(self):
        pref=self.w.store.option(self.locationKey())
        return '새 작품 위치  /  '+('스토리닷 아래' if pref=='group' else '내 드라이브 바로 아래' if pref=='direct' else '연결할 때 선택')

    def survey(self,callback,include_remote=False):
        if self.busy or not self.dialog or not self.a.cfg or not self.w.flush():return
        owner=self.a.cfg['owner'];dlg=self.dialog
        self.busy=True;self.paint()
        if include_remote:
            self.organizer.setText('작품과 판본 확인 중…')
        def done(result,error):
            self.busy=False;self.paint()
            if dlg!=self.dialog or self.a.cfg.get('owner')!=owner:return
            if include_remote:self.organizer.setText('기존 작품 정리')
            if error or not result:return msg(dlg,error or '폴더 목록을 가져오지 못했습니다. 연결을 확인하세요.')
            try:callback(*result,owner)
            except (ValueError,OSError,KeyError) as e:msg(dlg,'저장 위치 확인 필요\n'+str(e))
        known={t['book']:t for t in self.w.store.all('select book,owner,folder from sd_books')}
        path=folders.storage(self.a)
        def read():
            client=self.a.client()
            root,rows=folders.scan(client,owner)
            if not include_remote:return root,rows
            local={}
            for key,t in known.items():
                if t['owner']!=owner or not t['folder']:continue
                try:
                    row=folders.find(rows,owner,folders.BOOK,key)
                    folders.check(row and row['id']==t['folder'],'기존 폴더 확인 필요')
                    local[key]=folders.manifest(client,t)
                except ValueError as e:local[key]=str(e)
            return root,rows,(*folders.remote_candidates(client,owner,rows,known,path,root),local)
        self.w.worker(read,done)

    def chooseLocation(self,b=None):
        def choose(root,rows,owner):
            group='';error=''
            try:group=folders.parent(rows,owner,root)
            except ValueError as e:error=str(e)
            pref=self.w.store.option(self.locationKey())
            options=['스토리닷 폴더 아래','내 드라이브 바로 아래']
            note='새 작품은 선택한 위치에 작품 제목으로 저장합니다. 같은 제목은 뒤에 구분 번호를 붙입니다. 기존 작품은 이동하지 않습니다.'
            if self.legacy:note+='\n이전 테스트 연결입니다. 일반 연결에서 만든 폴더는 보이지 않으며, 이 연결에서 만든 전용 폴더는 별도로 표시됩니다.'
            if error:note+='\n상위 폴더 확인 필요 / '+error
            elif not group:note+='\n‘스토리닷’을 고르면 연결 시 전용 폴더를 만듭니다. 같은 이름의 개인 폴더는 사용하지 않습니다.'
            else:note+='\n전용 폴더 / '+next(f['name'] for f in rows if f['id']==group)[:60]
            if b is not None:note+='\n\n이 작품의 제목과 목표, 모든 회차 제목과 본문을 저장하고 동기화합니다. 판본은 읽을 수 있는 파일입니다. 공유하지 마세요.'
            choice,ok=QInputDialog.getItem(self.dialog,'새 작품 저장 위치' if b is None else '이 작품 연결 / 저장 위치',note,
                options,int(pref=='direct' or (not pref and self.legacy)),False)
            if not ok or self.a.cfg.get('owner')!=owner:return
            if choice==options[0] and error:return msg(self.dialog,error)
            grouped=choice==options[0]
            if b is not None:
                if b!=self.w.bid or not self.w.flush():return
                self.s.link(b,owner,grouped,group)
            self.w.store.put(self.locationKey(),'group' if grouped else 'direct')
            self.paint()
            if b is not None:self.syncNow()
        self.survey(choose)

    def detectFolders(self):
        dlg=self.dialog
        if not dlg or not self.a.cfg or self.a.cfg.get('expires_at',float('inf'))<=time.time():return
        if self.busy:
            QTimer.singleShot(700,lambda:self.detectFolders() if self.dialog==dlg else None)
            return
        self.organizer.setText('기존 작품 정리')
        self.folderHint.hide()
        self.survey(self.folderCount)

    def folderCount(self,root,rows,owner):
        direct=[x for x in rows if x.get('parents')==[root] and not x.get('trashed')
                and valid((x.get('appProperties') or {}).get(folders.BOOK))]
        ids={x['id'] for x in rows if not x.get('trashed')}
        missing=sum(1 for x in self.w.store.all('select folder from sd_books where owner=?',owner)
                    if x['folder'] and x['folder'] not in ids)
        self.organizer.setText(f'기존 작품 {len(direct)}개 자동 정리' if direct else '기존 작품 정리')
        if missing:self.folderHint.setText(f'연결 폴더 {missing}개 확인 필요 / 기존 Google 계정과 연결 방식을 확인하세요.')
        else:self.folderHint.setText('내 드라이브에 흩어진 작품을 찾았습니다. 먼저 목록을 확인하세요.' if direct else '')
        self.folderHint.setVisible(bool(self.folderHint.text()))

    def organize(self,automatic=False):
        self.survey(lambda root,rows,extra,owner:self.preview(root,rows,owner,extra,automatic),True)

    def recoverCopies(self):
        if not self.a.cfg:return
        path=folders.storage(self.a)
        indices=sorted(path.glob('*/index.json'),key=lambda p:p.stat().st_mtime,reverse=True)
        if not indices:return msg(self.dialog,'아직 이동 전 복구 사본이 없습니다.')
        def stamp(seconds):return datetime.fromtimestamp(seconds).strftime('%Y-%m-%d %H:%M')
        try:
            choices=[];paths=[]
            for p in indices:
                try:
                    record=folders.load(p)
                    folders.check(record['owner']==self.a.cfg['owner'] and valid(record['book']) and
                                  p.parent.name==record['backup'] and record['files'])
                    book=self.w.store.one('select b from sd_books where book=?',record['book'])
                    title=self.w.store.book(book['b']).get('title','') if book else '이전 작품'
                    choices.append(f"{len(paths)+1}. {stamp(p.stat().st_mtime)}  /  {title[:40]}  /  {record['book'][:8]}")
                    paths.append(p)
                except (ValueError,OSError,KeyError,TypeError,OverflowError):continue
            if not choices:return msg(self.dialog,'읽을 수 있는 복구 목록이 없습니다. 사본 파일은 그대로 유지합니다.')
            note='읽기 전용으로 열 사본을 선택하세요.'
            if len(paths)!=len(indices):note+=f'\n목록을 확인할 수 없는 사본 {len(indices)-len(paths)}개는 제외했습니다.'
            pick,ok=QInputDialog.getItem(self.dialog,'이동 전 복구 사본',note,choices,0,False)
            if not ok:return
            index=paths[choices.index(pick)]
            record=folders.load(index)
            versions=[];broken=0
            for filename in record['files']:
                try:
                    v=folders.recover(index,record,filename)
                    versions.append((v['pos'],-v['at'],filename,v['title'][:35],stamp(v['at']/1000)))
                except (ValueError,KeyError,OSError,OverflowError,TypeError):broken+=1
            if not versions:return msg(self.dialog,'검증에 성공한 판본이 없습니다. 다른 복구 사본을 선택하세요.')
            versions.sort()
            d,l=dialog(self.dialog,'이동 전 판본 보기',620,510)
            select=QComboBox()
            for pos,_,_,title,when in versions:select.addItem(f"{pos}화  /  {title}  /  {when}")
            text=area('',height=300);text.setReadOnly(True)
            def show(i):
                try:text.setPlainText(folders.recover(index,record,versions[i][2])['body'])
                except (ValueError,KeyError,OSError,TypeError):text.setPlainText('이 판본을 확인할 수 없습니다.')
            select.currentIndexChanged.connect(show);show(0)
            if broken:l.addWidget(label(f'검증하지 못한 판본 {broken}개를 제외했습니다. 다른 복구 사본도 확인하세요.','muted',True))
            l.addWidget(select);l.addWidget(text,1)
            l.addWidget(label('필요한 부분만 복사하세요. 현재 원고는 바뀌지 않습니다.','muted',True))
            l.addLayout(box(1,btn('닫기',d.accept)))
            d.exec()
        except (ValueError,KeyError,OSError,IndexError,OverflowError):msg(self.dialog,'복구 사본을 확인할 수 없습니다. 현재 원고는 유지됩니다.')

    def preview(self,root,rows,owner,extra,automatic=False):
        self.folderCount(root,rows,owner)
        path=folders.storage(self.a)
        entries=self.w.store.all('select * from sd_books where owner=?',owner)
        remote,skipped,local=extra
        group=folders.parent(rows,owner,root)
        d,l=dialog(self.dialog,'기존 작품 정리',665,560)
        if self.legacy:
            l.addWidget(label('이전 테스트 연결입니다. 일반 연결과 폴더를 공유하지 않습니다. 새 폴더를 만들면 같은 이름의 폴더가 따로 생길 수 있습니다.','muted',True))
        l.addWidget(label('Google 계정  /  '+(self.a.cfg.get('email') or '현재 로그인한 계정')+'     '+(
            '스토리닷 폴더 새로 만들기' if not group else '전용 폴더  /  스토리닷 ('+group[-6:]+')'),'brand',True))
        caution=label('주의   폴더 안의 모든 항목이 함께 이동합니다.','amber',True)
        caution.setStyleSheet('font-size:14px;font-weight:700;')
        l.addWidget(caution)
        l.addWidget(label('현재 연결에서 앱에 보이지 않는 파일도 함께 이동할 수 있습니다. 복구 사본에는 확인한 원고만 포함됩니다. 다른 파일이 있다면 해당 폴더의 선택을 해제하세요.','',True))
        l.addWidget(label('모든 기기에서 동기화를 마치고, 작업 중에는 원고나 폴더 위치, 공유 설정을 바꾸지 마세요.\n현재 연결에서 확인한 작품만 표시합니다. 제목이 같으면 원래 이름과 폴더 번호를 비교하세요.','muted',True))
        view=QListWidget();view.setMinimumHeight(125);l.addWidget(view,1)
        view.setItemDelegate(FolderRow(view))
        view.setWordWrap(True)
        view.setTextElideMode(Qt.ElideNone)
        view.setResizeMode(QListView.Adjust)
        view.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
        picks=[]
        def add(text,plan=None):
            item=QListWidgetItem(text,view)
            item.setToolTip(Qt.convertFromPlainText(text))
            if plan:
                item.setFlags(item.flags()|Qt.ItemIsUserCheckable)
                auto=automatic and plan[1].get('auto',False)
                item.setCheckState(Qt.Checked if auto else Qt.Unchecked);picks.append((item,plan))
            else:item.setFlags(Qt.NoItemFlags)
        for reason in skipped:add(reason)
        for t in entries+list(remote):
            b=t['b'];t['storage']=path
            if b is not None:t['work']=self.w.store.book(b)['title']
            title=t['work']
            count=len(t['sent']) if b is None else self.w.store.one('select count(*) as n from sd_nodes where b=? and sent=1',b)['n']
            desc=title+('   /   Drive 전용' if b is None else '   /   PC 연결')+f'   /   판본 {count}개\n'
            try:
                f=folders.find(rows,owner,folders.BOOK,t['book'])
                folders.check(f and f['id']==t['folder'],'기존 폴더 확인 필요')
                desc='폴더 번호 끝 '+f['id'][-6:]+'   /   '+desc
                files=t['remoteFiles'] if b is None else local.get(t['book'])
                folders.check(isinstance(files,dict) and files,files if isinstance(files,str) else '폴더 내용을 확인할 수 없습니다.')
                if b is not None:
                    names={v['filename'] for v in self.w.store.all('select filename from sd_nodes where b=? and sent=1',b)}
                    folders.check(names==set(files),'PC와 Drive 판본이 다릅니다. 먼저 동기화하세요.')
                pos=f['parents'][0]
                folders.check(pos in (root,group),'사용자 지정 위치 / 그대로 유지')
                folders.check(f.get('capabilities',{}).get('canMoveItemWithinDrive'),'이동 권한 없음')
                record=folders.load(folders.journal(t))
                if record:folders.binding(t,record)
                resume=record and record['stage'] not in ('done','stayed')
                retry_undo=record and record['stage']=='stayed' and record['to']==root
                rename=not resume and not retry_undo and pos==group and f['name']!=folders.folder_name(rows,group,t)
                if resume:
                    folders.check(pos in (record['from'],record['to']) and record['folder']==t['folder'] and
                                  (not record['group'] or record['group']==group),'이동 기록과 위치가 다릅니다.')
                    origin=record['from']
                else:
                    origin=pos
                    if origin!=root and not rename:
                        folders.check(record and record['group']==group and
                            ((record['stage']=='done' and record['from']==root) or
                             (record['stage']=='stayed' and record['to']==root)),'스토리닷 아래 / 이 PC의 이동 기록 없음')
                folders.check(t['active'],'동기화 중지됨 / 먼저 다시 연결하세요.')
                folders.check(not self.issues.get(b),'충돌 비교 필요')
                folders.check(resume or self.phase.get(b) not in ('보류','로그인 확인','전송 대기'),'먼저 지금 동기화로 확인하세요.')
                folders.check(count and not self.w.store.one('select 1 from sd_nodes where b=? and sent=0',b),'지금 동기화 필요')
                plan={'root':root,'group':group,'from':origin,'to':group if origin==root else root}
                plan.update(work=t['work'],sourceName=f['name'],selected=folders.selection(t,f),approvedFiles=files.copy())
                if record and origin!=root and not rename:
                    plan['undoName']=folders.undo_name(record)
                standard=f['name'] in ('스토리닷 '+t['book'][:8],t['work'])
                plan['auto']=standard and not resume and not record and (origin==root or rename) and not self.legacy
                if rename:plan['rename']=folders.folder_name(rows,group,t)
                route=''
                if resume and pos==record['to']:
                    plan['verify_only']=True
                    route='현재 위치 확인만 진행 / 추가 이동 없음'
                plan['description']=desc+('이어서 정리  /  ' if resume else '')
                add(plan['description']+route,(t,plan,title+' ('+f['id'][-6:]+')'))
            except (OSError,KeyError,ValueError) as e:add(desc+str(e))
        if not view.count():add('정리할 작품이 없습니다.')
        acknowledge=QCheckBox('선택한 폴더의 현재 이름, 변경될 이름과 위치를 확인했습니다.')
        l.addWidget(acknowledge)
        go=btn('선택한 폴더 정리',d.accept,role='primary')
        def routes():
            acknowledge.setChecked(False)
            reserved=list(rows)
            with QSignalBlocker(view):
                for item,(t,plan,_) in picks:
                    if plan.get('verify_only'):continue
                    src=plan['sourceName']
                    if plan.get('rename'):
                        dest=plan['rename'];route='이름만 변경  /  '+src+' → '+dest
                    else:
                        dest=plan.get('undoName') or folders.folder_name(reserved,plan['to'],t)
                        if plan['from']==root:route='내 드라이브 / '+src+'  →  스토리닷 / '+dest
                        else:route='되돌리기  /  스토리닷 / '+src+'  →  내 드라이브 / '+dest
                    plan['approvedTarget']=dest
                    if item.checkState()==Qt.Checked:
                        reserved.append(dict(id=t['folder'],name=dest,parents=[plan['group'] if plan.get('rename') else plan['to']]))
                    text=plan['description']+route
                    item.setText(text)
                    item.setToolTip(Qt.convertFromPlainText(text))
            view.doItemsLayout()
            update()
        def update():
            selected=[p for item,p in picks if item.checkState()==Qt.Checked]
            n=sum(not p[1].get('verify_only') for p in selected)
            caption=f'선택한 {n}개 폴더 정리' if n or not selected else '위치 확인'
            actions=[p[1] for p in selected if not p[1].get('verify_only')]
            undos=[plan for plan in actions if plan['from']!=root and not plan.get('rename')]
            if undos and len(undos)!=len(actions):
                go.setEnabled(False);go.setText('되돌리기는 따로 선택하세요');return
            if len({(a['group'] if a.get('rename') else a['to'],a['approvedTarget']) for a in actions})!=len(actions):
                go.setEnabled(False);go.setText('같은 이름의 폴더는 따로 선택하세요');return
            if n and len(selected)>n:caption+=f' / {len(selected)-n}개 위치 확인'
            acknowledge.setVisible(bool(n))
            go.setEnabled(bool(selected) and (not n or acknowledge.isChecked()));go.setText(caption)
        view.itemChanged.connect(routes);acknowledge.toggled.connect(update);routes()
        def recovery():
            if path.is_dir():QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))
            else:msg(d,'아직 이동 전 복구 사본이 없습니다.')
        l.addLayout(box(btn('복구 사본 위치',recovery,role='link'),1,btn('취소',d.reject),go))
        if not d.exec() or not go.isEnabled():return
        queue=[p for item,p in picks if item.checkState()==Qt.Checked]
        if queue and self.a.cfg.get('owner')==owner:self.moveSelected(queue)

    def moveSelected(self,queue):
        self.busy=True;self.paint()
        results=[];total=len(queue)
        bar=QProgressDialog('판본을 대조합니다.','현재 작품 후 중단',0,total,self.dialog)
        bar.setWindowTitle('기존 작품 정리');bar.setWindowModality(Qt.ApplicationModal)
        bar.setAutoClose(False);bar.setAutoReset(False);bar.show()
        progress=QTimer(bar)
        def finish():
            progress.stop()
            for _,_,title in queue:results.append(title+' / 위치 유지')
            bar.close();bar.deleteLater();self.busy=False;self.paint()
            msg(self.dialog or self.w,'\n'.join(results),'폴더 정리 결과')
            if self.dialog:self.detectFolders()
        def step():
            if not queue or bar.wasCanceled():return finish()
            bar.setValue(total-len(queue))
            if bar.wasCanceled():return finish()
            old,plan,title=queue.pop(0);b=old['b']
            bar.setLabelText(title+'\n복구 사본과 Drive 판본을 대조합니다.')
            try:
                folders.check(self.w.flush() and self.a.cfg.get('owner')==old['owner'])
                if b is None:
                    folders.check(not self.w.store.one('select 1 from sd_books where book=?',old['book']))
                    t=old
                else:t=self.s.prepare(b)
                folders.check(all(t[k]==old[k] for k in ('book','folder','owner')))
                if t['pending'] or self.issues.get(b):
                    results.append(title+' / 위치 유지 / 먼저 동기화와 충돌 비교를 마쳐 주세요.')
                    self.due[b]=0
                    return QTimer.singleShot(0,step)
                # Verify each local blob, retaining only its digest for long manuscripts.
                if b is not None:
                    verified=set()
                    for n,raw in self.w.store.db.execute('select filename,raw from sd_nodes where b=?',(b,)):
                        folders.check(folders.name(raw)==n,'PC 판본 검사 실패')
                        verified.add(n)
                    t.update(storage=old['storage'],episodes=self.w.store.all('select e,ep,tip from sd_map where b=?',b),
                             verified=verified)
            except Exception as e:
                results.append(title+' / 위치 유지 / '+str(e));return finish()
            def showProgress():
                if not bar.wasCanceled() and t.get('progress'):bar.setLabelText(title+'\n'+t['progress'])
            progress.timeout.connect(showProgress);progress.start(400)
            def done(result,error):
                progress.stop();progress.timeout.disconnect(showProgress)
                if not result and not error:error='응답을 받지 못했습니다. 지금 동기화로 실제 위치를 확인하세요.'
                if b is not None:self.due[b]=0
                results.append(title+' / '+('확인 필요 / '+error if error else result))
                if error:
                    if b is not None:self.failed(b,ValueError(error))
                    return finish()
                step()
            def execute():
                try:return folders.move(self.a,t,plan)
                except OSError as exc:
                    if exc.errno==28:raise ValueError('PC 저장 공간이 부족합니다. 복구 사본과 이동 기록을 확인하세요.') from exc
                    raise
            self.w.worker(execute,done)
        step()
