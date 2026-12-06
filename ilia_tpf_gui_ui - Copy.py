# -*- coding: utf-8 -*-

################################################################################
## Form generated from reading UI file 'ilia_tpf_gui.ui'
##
## Created by: Qt User Interface Compiler version 6.12.0
##
## WARNING! All changes made in this file will be lost when recompiling UI file!
################################################################################

from PySide6.QtCore import (QCoreApplication, QDate, QDateTime, QLocale,
    QMetaObject, QObject, QPoint, QRect,
    QSize, QTime, QUrl, Qt)
from PySide6.QtGui import (QBrush, QColor, QConicalGradient, QCursor,
    QFont, QFontDatabase, QGradient, QIcon,
    QImage, QKeySequence, QLinearGradient, QPainter,
    QPalette, QPixmap, QRadialGradient, QTransform)
from PySide6.QtWidgets import (QApplication, QMainWindow, QMenuBar, QPushButton,
    QSizePolicy, QStatusBar, QVBoxLayout, QWidget)

class Ui_tpf_proc(object):
    def setupUi(self, tpf_proc):
        if not tpf_proc.objectName():
            tpf_proc.setObjectName(u"tpf_proc")
        tpf_proc.resize(1200, 716)
        self.centralwidget = QWidget(tpf_proc)
        self.centralwidget.setObjectName(u"centralwidget")
        self.verticalLayout = QVBoxLayout(self.centralwidget)
        self.verticalLayout.setObjectName(u"verticalLayout")
        self.wTPF_LCmatrix = QWidget(self.centralwidget)
        self.wTPF_LCmatrix.setObjectName(u"wTPF_LCmatrix")

        self.verticalLayout.addWidget(self.wTPF_LCmatrix)

        self.wLC = QWidget(self.centralwidget)
        self.wLC.setObjectName(u"wLC")

        self.verticalLayout.addWidget(self.wLC)

        self.wControlPanel = QWidget(self.centralwidget)
        self.wControlPanel.setObjectName(u"wControlPanel")
        self.pushButton = QPushButton(self.wControlPanel)
        self.pushButton.setObjectName(u"pushButton")
        self.pushButton.setGeometry(QRect(20, 20, 81, 26))

        self.verticalLayout.addWidget(self.wControlPanel)

        self.verticalLayout.setStretch(0, 5)
        self.verticalLayout.setStretch(1, 3)
        self.verticalLayout.setStretch(2, 1)
        tpf_proc.setCentralWidget(self.centralwidget)
        self.menubar = QMenuBar(tpf_proc)
        self.menubar.setObjectName(u"menubar")
        self.menubar.setGeometry(QRect(0, 0, 1200, 33))
        tpf_proc.setMenuBar(self.menubar)
        self.statusbar = QStatusBar(tpf_proc)
        self.statusbar.setObjectName(u"statusbar")
        tpf_proc.setStatusBar(self.statusbar)

        self.retranslateUi(tpf_proc)

        QMetaObject.connectSlotsByName(tpf_proc)
    # setupUi

    def retranslateUi(self, tpf_proc):
        tpf_proc.setWindowTitle(QCoreApplication.translate("tpf_proc", u"ILIA - TPF Processing", None))
        self.pushButton.setText(QCoreApplication.translate("tpf_proc", u"PushButton", None))
    # retranslateUi

