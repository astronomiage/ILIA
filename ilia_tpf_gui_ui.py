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
from PySide6.QtWidgets import (QApplication, QComboBox, QHBoxLayout, QLabel,
    QLineEdit, QMainWindow, QMenuBar, QPushButton,
    QSizePolicy, QSlider, QStatusBar, QVBoxLayout,
    QWidget)

class Ui_tpf_proc(object):
    def setupUi(self, tpf_proc):
        if not tpf_proc.objectName():
            tpf_proc.setObjectName(u"tpf_proc")
        tpf_proc.resize(1360, 820)
        self.centralwidget = QWidget(tpf_proc)
        self.centralwidget.setObjectName(u"centralwidget")
        self.verticalLayout = QVBoxLayout(self.centralwidget)
        self.verticalLayout.setObjectName(u"verticalLayout")
        self.wTPF_LCmatrix = QWidget(self.centralwidget)
        self.wTPF_LCmatrix.setObjectName(u"wTPF_LCmatrix")
        self.horizontalLayout_top = QHBoxLayout(self.wTPF_LCmatrix)
        self.horizontalLayout_top.setSpacing(6)
        self.horizontalLayout_top.setObjectName(u"horizontalLayout_top")
        self.horizontalLayout_top.setContentsMargins(0, 0, 0, 0)
        self.wTPF_Image = QWidget(self.wTPF_LCmatrix)
        self.wTPF_Image.setObjectName(u"wTPF_Image")

        self.horizontalLayout_top.addWidget(self.wTPF_Image)

        self.wTPF_Matrix = QWidget(self.wTPF_LCmatrix)
        self.wTPF_Matrix.setObjectName(u"wTPF_Matrix")

        self.horizontalLayout_top.addWidget(self.wTPF_Matrix)

        self.horizontalLayout_top.setStretch(0, 1)
        self.horizontalLayout_top.setStretch(1, 1)

        self.verticalLayout.addWidget(self.wTPF_LCmatrix)

        self.wLC = QWidget(self.centralwidget)
        self.wLC.setObjectName(u"wLC")

        self.verticalLayout.addWidget(self.wLC)

        self.wControlPanel = QWidget(self.centralwidget)
        self.wControlPanel.setObjectName(u"wControlPanel")
        self.verticalLayout_controls = QVBoxLayout(self.wControlPanel)
        self.verticalLayout_controls.setSpacing(4)
        self.verticalLayout_controls.setObjectName(u"verticalLayout_controls")
        self.verticalLayout_controls.setContentsMargins(6, 2, 6, 4)
        self.horizontalLayout_slider = QHBoxLayout()
        self.horizontalLayout_slider.setObjectName(u"horizontalLayout_slider")
        self.bttnMedianFrame = QPushButton(self.wControlPanel)
        self.bttnMedianFrame.setObjectName(u"bttnMedianFrame")
        self.bttnMedianFrame.setCheckable(True)
        self.bttnMedianFrame.setChecked(True)

        self.horizontalLayout_slider.addWidget(self.bttnMedianFrame)

        self.sliderFrame = QSlider(self.wControlPanel)
        self.sliderFrame.setObjectName(u"sliderFrame")
        self.sliderFrame.setOrientation(Qt.Orientation.Horizontal)

        self.horizontalLayout_slider.addWidget(self.sliderFrame)

        self.lblFrameInfo = QLabel(self.wControlPanel)
        self.lblFrameInfo.setObjectName(u"lblFrameInfo")
        self.lblFrameInfo.setMinimumSize(QSize(240, 0))

        self.horizontalLayout_slider.addWidget(self.lblFrameInfo)


        self.verticalLayout_controls.addLayout(self.horizontalLayout_slider)

        self.horizontalLayout_buttons = QHBoxLayout()
        self.horizontalLayout_buttons.setObjectName(u"horizontalLayout_buttons")
        self.leTICName = QLineEdit(self.wControlPanel)
        self.leTICName.setObjectName(u"leTICName")
        self.leTICName.setMaximumSize(QSize(125, 16777215))

        self.horizontalLayout_buttons.addWidget(self.leTICName)

        self.bttnSearchTESSCut = QPushButton(self.wControlPanel)
        self.bttnSearchTESSCut.setObjectName(u"bttnSearchTESSCut")

        self.horizontalLayout_buttons.addWidget(self.bttnSearchTESSCut)

        self.cmbSector = QComboBox(self.wControlPanel)
        self.cmbSector.setObjectName(u"cmbSector")
        self.cmbSector.setMinimumSize(QSize(100, 0))

        self.horizontalLayout_buttons.addWidget(self.cmbSector)

        self.bttnDownloadTPF = QPushButton(self.wControlPanel)
        self.bttnDownloadTPF.setObjectName(u"bttnDownloadTPF")

        self.horizontalLayout_buttons.addWidget(self.bttnDownloadTPF)

        self.bttnLoadTPFFile = QPushButton(self.wControlPanel)
        self.bttnLoadTPFFile.setObjectName(u"bttnLoadTPFFile")

        self.horizontalLayout_buttons.addWidget(self.bttnLoadTPFFile)

        self.bttnPipelineMask = QPushButton(self.wControlPanel)
        self.bttnPipelineMask.setObjectName(u"bttnPipelineMask")

        self.horizontalLayout_buttons.addWidget(self.bttnPipelineMask)

        self.bttnGaiaOverlay = QPushButton(self.wControlPanel)
        self.bttnGaiaOverlay.setObjectName(u"bttnGaiaOverlay")
        self.bttnGaiaOverlay.setCheckable(True)

        self.horizontalLayout_buttons.addWidget(self.bttnGaiaOverlay)

        self.bttnCenterMask = QPushButton(self.wControlPanel)
        self.bttnCenterMask.setObjectName(u"bttnCenterMask")

        self.horizontalLayout_buttons.addWidget(self.bttnCenterMask)

        self.bttnClearMask = QPushButton(self.wControlPanel)
        self.bttnClearMask.setObjectName(u"bttnClearMask")

        self.horizontalLayout_buttons.addWidget(self.bttnClearMask)

        self.lblFrameSize = QLabel(self.wControlPanel)
        self.lblFrameSize.setObjectName(u"lblFrameSize")

        self.horizontalLayout_buttons.addWidget(self.lblFrameSize)

        self.cmbFrameSize = QComboBox(self.wControlPanel)
        self.cmbFrameSize.addItem("")
        self.cmbFrameSize.addItem("")
        self.cmbFrameSize.addItem("")
        self.cmbFrameSize.addItem("")
        self.cmbFrameSize.addItem("")
        self.cmbFrameSize.addItem("")
        self.cmbFrameSize.setObjectName(u"cmbFrameSize")

        self.horizontalLayout_buttons.addWidget(self.cmbFrameSize)

        self.lblContrast = QLabel(self.wControlPanel)
        self.lblContrast.setObjectName(u"lblContrast")

        self.horizontalLayout_buttons.addWidget(self.lblContrast)

        self.cmbContrast = QComboBox(self.wControlPanel)
        self.cmbContrast.addItem("")
        self.cmbContrast.addItem("")
        self.cmbContrast.addItem("")
        self.cmbContrast.addItem("")
        self.cmbContrast.addItem("")
        self.cmbContrast.setObjectName(u"cmbContrast")

        self.horizontalLayout_buttons.addWidget(self.cmbContrast)

        self.bttnPlotPixelLC = QPushButton(self.wControlPanel)
        self.bttnPlotPixelLC.setObjectName(u"bttnPlotPixelLC")

        self.horizontalLayout_buttons.addWidget(self.bttnPlotPixelLC)

        self.bttnZoomLC = QPushButton(self.wControlPanel)
        self.bttnZoomLC.setObjectName(u"bttnZoomLC")

        self.horizontalLayout_buttons.addWidget(self.bttnZoomLC)

        self.bttnSaveFinalLC = QPushButton(self.wControlPanel)
        self.bttnSaveFinalLC.setObjectName(u"bttnSaveFinalLC")

        self.horizontalLayout_buttons.addWidget(self.bttnSaveFinalLC)

        self.bttnSendToMain = QPushButton(self.wControlPanel)
        self.bttnSendToMain.setObjectName(u"bttnSendToMain")

        self.horizontalLayout_buttons.addWidget(self.bttnSendToMain)


        self.verticalLayout_controls.addLayout(self.horizontalLayout_buttons)


        self.verticalLayout.addWidget(self.wControlPanel)

        self.verticalLayout.setStretch(0, 6)
        self.verticalLayout.setStretch(1, 3)
        self.verticalLayout.setStretch(2, 1)
        tpf_proc.setCentralWidget(self.centralwidget)
        self.menubar = QMenuBar(tpf_proc)
        self.menubar.setObjectName(u"menubar")
        self.menubar.setGeometry(QRect(0, 0, 1360, 33))
        tpf_proc.setMenuBar(self.menubar)
        self.statusbar = QStatusBar(tpf_proc)
        self.statusbar.setObjectName(u"statusbar")
        tpf_proc.setStatusBar(self.statusbar)

        self.retranslateUi(tpf_proc)

        QMetaObject.connectSlotsByName(tpf_proc)
    # setupUi

    def retranslateUi(self, tpf_proc):
        tpf_proc.setWindowTitle(QCoreApplication.translate("tpf_proc", u"ILIA - TPF Processing", None))
        self.bttnMedianFrame.setText(QCoreApplication.translate("tpf_proc", u"Median Image", None))
        self.lblFrameInfo.setText(QCoreApplication.translate("tpf_proc", u"Frame: 0 / 0", None))
        self.leTICName.setPlaceholderText(QCoreApplication.translate("tpf_proc", u"TIC ID (e.g. 25155310)", None))
        self.bttnSearchTESSCut.setText(QCoreApplication.translate("tpf_proc", u"Search TESSCut", None))
        self.bttnDownloadTPF.setText(QCoreApplication.translate("tpf_proc", u"Download Cutout", None))
        self.bttnLoadTPFFile.setText(QCoreApplication.translate("tpf_proc", u"Open FITS", None))
        self.bttnPipelineMask.setText(QCoreApplication.translate("tpf_proc", u"Threshold Mask", None))
        self.bttnGaiaOverlay.setText(QCoreApplication.translate("tpf_proc", u"Gaia Overlay", None))
        self.bttnCenterMask.setText(QCoreApplication.translate("tpf_proc", u"Center 1-Px", None))
        self.bttnClearMask.setText(QCoreApplication.translate("tpf_proc", u"Clear Mask", None))
        self.lblFrameSize.setText(QCoreApplication.translate("tpf_proc", u"Size:", None))
        self.cmbFrameSize.setItemText(0, QCoreApplication.translate("tpf_proc", u"11x11", None))
        self.cmbFrameSize.setItemText(1, QCoreApplication.translate("tpf_proc", u"15x15", None))
        self.cmbFrameSize.setItemText(2, QCoreApplication.translate("tpf_proc", u"9x9", None))
        self.cmbFrameSize.setItemText(3, QCoreApplication.translate("tpf_proc", u"7x7", None))
        self.cmbFrameSize.setItemText(4, QCoreApplication.translate("tpf_proc", u"5x5", None))
        self.cmbFrameSize.setItemText(5, QCoreApplication.translate("tpf_proc", u"Full", None))

        self.lblContrast.setText(QCoreApplication.translate("tpf_proc", u"Contrast:", None))
        self.cmbContrast.setItemText(0, QCoreApplication.translate("tpf_proc", u"Log", None))
        self.cmbContrast.setItemText(1, QCoreApplication.translate("tpf_proc", u"Linear", None))
        self.cmbContrast.setItemText(2, QCoreApplication.translate("tpf_proc", u"Sqrt", None))
        self.cmbContrast.setItemText(3, QCoreApplication.translate("tpf_proc", u"Asinh", None))
        self.cmbContrast.setItemText(4, QCoreApplication.translate("tpf_proc", u"ZScale (99%)", None))

        self.bttnPlotPixelLC.setText(QCoreApplication.translate("tpf_proc", u"Plot Pixel LC", None))
        self.bttnZoomLC.setText(QCoreApplication.translate("tpf_proc", u"Zoom LC", None))
        self.bttnSaveFinalLC.setText(QCoreApplication.translate("tpf_proc", u"Save CSV", None))
        self.bttnSendToMain.setText(QCoreApplication.translate("tpf_proc", u"Send to Main", None))
    # retranslateUi

